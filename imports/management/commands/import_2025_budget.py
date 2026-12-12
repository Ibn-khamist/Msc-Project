import hashlib
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from django.contrib.auth import get_user_model
from accounts.models import UserProfile

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count, Sum
from django.utils import timezone

from budget.models import (
    FiscalYear,
    MDA,
    MDAHistoricalCode,
    EconomicCode,
    Programme,
    FundingSource,
    FinancialRecord,
)
from imports.models import ImportBatch
from governance.models import AuditLog


ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def chunks(items, size=500):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def parse_money(value, description):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise CommandError(f"Invalid monetary value for {description}: {value!r}")

    if not amount.is_finite() or amount <= ZERO:
        raise CommandError(
            f"Amount must be a positive finite number for {description}: {value!r}"
        )

    return amount.quantize(CENT)


def sha256_file(file_field):
    digest = hashlib.sha256()

    with file_field.open("rb") as source:
        for chunk_data in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk_data)

    return digest.hexdigest()


class Command(BaseCommand):
    help = (
        "Import an approved 2025 budget batch into FinancialRecord. "
        "Runs as a dry run unless --apply is supplied."
    )

    def resolve_actor(self, username):
        """Validate the user responsible for importing financial records."""

        if not username:
            raise CommandError(
                "--actor is required when --apply is supplied."
            )

        User = get_user_model()

        actor = User.objects.filter(
            username=username,
            is_active=True,
        ).first()

        if actor is None:
            raise CommandError(
                f"Active user '{username}' does not exist."
            )

        if not actor.is_superuser:
            try:
                role = actor.profile.role
            except UserProfile.DoesNotExist:
                role = None

            if role not in {"ADMIN", "DATA_OFFICER"}:
                raise CommandError(
                    "Only ADMIN and DATA_OFFICER users can import "
                    "financial records."
                )

        return actor

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-id",
            type=int,
            required=True,
            help="ID of the approved import batch.",
        )

        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually create FinancialRecord entries.",
        )

        parser.add_argument(
            "--actor",
            type=str,
            help="Username of the authorised user performing the import.",
        )



    def handle(self, *args, **options):
        batch_id = options["batch_id"]
        apply_changes = options["apply"]

        actor = None

        if apply_changes:
            actor = self.resolve_actor(options.get("actor"))

        with transaction.atomic():
            try:
                batch = ImportBatch.objects.select_for_update().get(pk=batch_id)
            except ImportBatch.DoesNotExist:
                raise CommandError(f"Import batch {batch_id} does not exist.")

            # Protect FY2025 import batch identity.
            if batch.pk != 4:
                raise CommandError(
                    "This command accepts only FY2025 Import Batch ID 4."
                )

            if batch.title != "Zamfara State 2025 Approved Original Budget":
                raise CommandError(
                    "FY2025 import batch title does not match."
                )

            # ---------------------------------------------------------
            # 1. Verify that the batch is approved and not already loaded.
            # ---------------------------------------------------------
            if batch.status != "APPROVED":
                raise CommandError(
                    f"Batch status is {batch.status}. "
                    "Only APPROVED batches can be imported."
                )

            if batch.imported_records != 0 or batch.imported_at is not None:
                raise CommandError(
                    "This batch already has import information. "
                    "Import has been stopped to prevent duplicate records."
                )

            if batch.imported_total != ZERO:
                raise CommandError(
                    "The batch already has a non-zero imported total. "
                    "Import has been stopped."
                )

            if not batch.file or not batch.file.name:
                raise CommandError("The source workbook is not attached.")

            if not batch.file.storage.exists(batch.file.name):
                raise CommandError("The stored source workbook cannot be found.")

            if not batch.source_sha256:
                raise CommandError("The batch has no recorded SHA-256 hash.")

            actual_hash = sha256_file(batch.file)

            if actual_hash != batch.source_sha256:
                raise CommandError(
                    "Source workbook integrity check failed. "
                    "The stored workbook does not match the approved file."
                )

            # ---------------------------------------------------------
            # 2. Verify source-row and staging-record counts.
            # ---------------------------------------------------------
            classified_rows = (
                batch.valid_rows
                + batch.invalid_rows
                + batch.duplicate_rows
                + batch.zero_rows
                + batch.blank_rows
            )

            if classified_rows != batch.total_rows:
                raise CommandError(
                    f"Source-row reconciliation failed: {classified_rows} "
                    f"classified rows versus {batch.total_rows} total rows."
                )

            staging_records = list(
                batch.staging_records.filter(status="VALID").order_by(
                    "source_sheet", "row_number"
                )
            )

            if len(staging_records) != batch.valid_rows:
                raise CommandError(
                    f"Expected {batch.valid_rows} valid staging records, "
                    f"but found {len(staging_records)}."
                )

            if batch.staging_records.exclude(status="VALID").exists():
                raise CommandError(
                    "Some staging records are not VALID. Import has been stopped."
                )

            if batch.invalid_rows or batch.duplicate_rows:
                raise CommandError(
                    "The batch reports invalid or duplicate rows."
                )

            # ---------------------------------------------------------
            # 3. Load reference tables into memory.
            # ---------------------------------------------------------
            try:
                fiscal_year = FiscalYear.objects.get(year=2025)
            except FiscalYear.DoesNotExist:
                raise CommandError("Fiscal year 2025 is missing from the database.")

            mda_lookup = MDA.objects.in_bulk(field_name="code")

            historical_mda_lookup = {
                item.historical_code: item.mda.code
                for item in MDAHistoricalCode.objects.filter(
                    fiscal_year=fiscal_year
                ).select_related("mda")
            }
            economic_lookup = EconomicCode.objects.in_bulk(field_name="code")
            funding_lookup = FundingSource.objects.in_bulk(field_name="code")
            programme_lookup = Programme.objects.in_bulk(field_name="code")

            valid_categories = {
                choice[0] for choice in FinancialRecord.CATEGORY_CHOICES
            }

            # ---------------------------------------------------------
            # 4. Build and validate all FinancialRecord objects.
            #    Nothing is written to the database at this stage.
            # ---------------------------------------------------------
            financial_records = []

            source_rows_by_category = defaultdict(int)
            source_totals_by_category = defaultdict(lambda: ZERO)
            record_counts_by_category = defaultdict(int)
            allocation_totals_by_category = defaultdict(lambda: ZERO)

            for staged in staging_records:
                raw = staged.raw_data or {}

                category = str(raw.get("record_category") or "").strip()

                if category not in valid_categories:
                    raise CommandError(
                        f"Invalid record category at {staged.source_sheet}, "
                        f"row {staged.row_number}: {category!r}"
                    )

                source_sheet = str(raw.get("source_sheet") or "").strip()
                source_row = raw.get("source_row")

                if source_sheet != staged.source_sheet:
                    raise CommandError(
                        f"Source sheet mismatch at staging row {staged.pk}."
                    )

                if source_row != staged.row_number:
                    raise CommandError(
                        f"Source row mismatch at staging row {staged.pk}."
                    )

                source_amount = parse_money(
                    raw.get("amount"),
                    f"{staged.source_sheet}, row {staged.row_number}",
                )

                mda_code = str(raw.get("resolved_mda_code") or "").strip()

                if not mda_code:
                    raise CommandError(
                        f"Missing resolved MDA code at "
                        f"{staged.source_sheet}, row {staged.row_number}."
                    )
                original_mda_code = str(
                    raw.get("mda_code") or ""
                ).strip()

                if not original_mda_code:
                    raise CommandError(
                        f"Missing original MDA code at "
                        f"{staged.source_sheet}, row {staged.row_number}."
                    )

                expected_mda_code = historical_mda_lookup.get(
                    original_mda_code,
                    original_mda_code
                )

                if mda_code != expected_mda_code:
                    raise CommandError(
                        f"Historical MDA mapping mismatch at "
                        f"{staged.source_sheet}, row {staged.row_number}: "
                        f"original={original_mda_code}, "
                        f"resolved={mda_code}, "
                        f"expected={expected_mda_code}."
                    )

                economic_code = str(raw.get("economic_code") or "").strip()
                programme_code = str(raw.get("programme_code") or "").strip()

                if not mda_code or mda_code not in mda_lookup:
                    raise CommandError(
                        f"Missing or unknown MDA code {mda_code!r} at "
                        f"{staged.source_sheet}, row {staged.row_number}."
                    )

                if not economic_code or economic_code not in economic_lookup:
                    raise CommandError(
                        f"Missing or unknown economic code {economic_code!r} at "
                        f"{staged.source_sheet}, row {staged.row_number}."
                    )

                if programme_code and programme_code not in programme_lookup:
                    raise CommandError(
                        f"Unknown programme code {programme_code!r} at "
                        f"{staged.source_sheet}, row {staged.row_number}."
                    )

                allocations = raw.get("funding_allocations")

                if not isinstance(allocations, list) or not allocations:
                    raise CommandError(
                        f"No funding allocation found at "
                        f"{staged.source_sheet}, row {staged.row_number}."
                    )

                allocation_total = ZERO
                prepared_allocations = []

                for allocation_index, allocation in enumerate(allocations):
                    funding_code = str(
                        allocation.get("code") or ""
                    ).strip()

                    if not funding_code or funding_code not in funding_lookup:
                        raise CommandError(
                            f"Unknown funding source {funding_code!r} at "
                            f"{staged.source_sheet}, row {staged.row_number}."
                        )

                    allocation_amount = parse_money(
                        allocation.get("amount"),
                        (
                            f"funding allocation {allocation_index + 1} at "
                            f"{staged.source_sheet}, row {staged.row_number}"
                        ),
                    )

                    allocation_total += allocation_amount
                    prepared_allocations.append(
                        (allocation_index, funding_code, allocation_amount)
                    )

                allocation_total = allocation_total.quantize(CENT)

                if allocation_total != source_amount:
                    raise CommandError(
                        f"Funding allocation mismatch at {staged.source_sheet}, "
                        f"row {staged.row_number}: source amount "
                        f"{source_amount} versus allocations {allocation_total}."
                    )

                source_fingerprint = str(
                    raw.get("fingerprint") or ""
                ).strip()

                if len(source_fingerprint) != 64:
                    raise CommandError(
                        f"Invalid source fingerprint at {staged.source_sheet}, "
                        f"row {staged.row_number}."
                    )

                description = str(raw.get("description") or "")
                source_file = str(raw.get("source_file") or "")

                if not source_file:
                    raise CommandError(
                        f"Missing source filename at {staged.source_sheet}, "
                        f"row {staged.row_number}."
                    )

                source_rows_by_category[category] += 1
                source_totals_by_category[category] += source_amount

                # Each funding allocation becomes its own financial record.
                for allocation_index, funding_code, allocation_amount in prepared_allocations:
                    fingerprint_source = (
                        f"{source_fingerprint}|"
                        f"allocation:{allocation_index}|"
                        f"funding:{funding_code}|"
                        f"amount:{allocation_amount:.2f}"
                    )

                    financial_fingerprint = hashlib.sha256(
                        fingerprint_source.encode("utf-8")
                    ).hexdigest()

                    financial_records.append(
                        FinancialRecord(
                            fiscal_year=fiscal_year,
                            mda=mda_lookup[mda_code],
                            economic_code=economic_lookup[economic_code],
                            programme=(
                                programme_lookup[programme_code]
                                if programme_code else None
                            ),
                            funding_source=funding_lookup[funding_code],
                            record_type="APPROVED_BUDGET",
                            record_category=category,
                            source_description=description,
                            amount=allocation_amount,
                            description=description,
                            source_file=source_file,
                            source_sheet=staged.source_sheet,
                            source_row=staged.row_number,
                            fingerprint=financial_fingerprint,
                        )
                    )

                    record_counts_by_category[category] += 1
                    allocation_totals_by_category[category] += allocation_amount

            # ---------------------------------------------------------
            # 5. Check category coverage and allocation reconciliation.
            # ---------------------------------------------------------
            expected_categories = valid_categories

            if set(source_rows_by_category) != expected_categories:
                missing = expected_categories - set(source_rows_by_category)
                extra = set(source_rows_by_category) - expected_categories

                raise CommandError(
                    f"Category coverage mismatch. Missing: {sorted(missing)}; "
                    f"unexpected: {sorted(extra)}."
                )

            for category in expected_categories:
                source_total = source_totals_by_category[category].quantize(CENT)
                allocation_total = allocation_totals_by_category[category].quantize(CENT)

                if source_total != allocation_total:
                    raise CommandError(
                        f"Category total mismatch for {category}: "
                        f"source {source_total}, allocations {allocation_total}."
                    )

            # ---------------------------------------------------------
            # 6. Check generated fingerprints and existing records.
            # ---------------------------------------------------------
            fingerprints = [record.fingerprint for record in financial_records]

            if len(fingerprints) != len(set(fingerprints)):
                raise CommandError(
                    "Duplicate fingerprints were generated within this batch."
                )

            existing_fingerprints = []

            for fingerprint_chunk in chunks(fingerprints):
                existing_fingerprints.extend(
                    FinancialRecord.objects.filter(
                        fingerprint__in=fingerprint_chunk
                    ).values_list("fingerprint", flat=True)
                )

            if existing_fingerprints:
                raise CommandError(
                    f"{len(existing_fingerprints)} matching financial-record "
                    "fingerprint(s) already exist. Import has been stopped."
                )

            total_imported = sum(
                (record.amount for record in financial_records),
                ZERO,
            ).quantize(CENT)

            # ---------------------------------------------------------
            # 7. Display the preflight report.
            # ---------------------------------------------------------
            self.stdout.write("")
            self.stdout.write(self.style.SUCCESS("2025 BUDGET IMPORT PREFLIGHT"))
            self.stdout.write(f"Batch ID: {batch.pk}")
            self.stdout.write(f"Batch title: {batch.title}")
            self.stdout.write(f"Batch status: {batch.status}")
            self.stdout.write(f"Source SHA-256 verified: {actual_hash}")
            self.stdout.write(f"Staging rows: {len(staging_records):,}")
            self.stdout.write(f"Financial records to create: {len(financial_records):,}")

            self.stdout.write("")
            self.stdout.write("CATEGORY BREAKDOWN")

            for category in sorted(source_rows_by_category):
                amount = allocation_totals_by_category[category].quantize(CENT)

                self.stdout.write(
                    f"{category:24} "
                    f"Source rows: {source_rows_by_category[category]:,} | "
                    f"Financial records: {record_counts_by_category[category]:,} | "
                    f"Amount: NGN {amount:,.2f}"
                )

            self.stdout.write("")
            self.stdout.write(f"Combined imported-record total: NGN {total_imported:,.2f}")

            if not apply_changes:
                self.stdout.write("")
                self.stdout.write(
                    self.style.WARNING(
                        "DRY RUN ONLY: No financial records or batch statuses "
                        "have been changed."
                    )
                )
                self.stdout.write(
                    "Review the report, then rerun with --apply to perform the import."
                )
                return

            # ---------------------------------------------------------
            # 8. Persist records and update the batch atomically.
            # ---------------------------------------------------------
            FinancialRecord.objects.bulk_create(
                financial_records,
                batch_size=500,
            )

            # Verify that every generated record was actually persisted.
            persisted_count = 0
            persisted_total = ZERO

            for fingerprint_chunk in chunks(fingerprints):
                result = FinancialRecord.objects.filter(
                    fingerprint__in=fingerprint_chunk
                ).aggregate(
                    record_count=Count("pk"),
                    amount_total=Sum("amount"),
                )

                persisted_count += result["record_count"]
                persisted_total += result["amount_total"] or ZERO

            persisted_total = persisted_total.quantize(CENT)

            if persisted_count != len(financial_records):
                raise CommandError(
                    f"Post-import count mismatch: expected {len(financial_records)}, "
                    f"found {persisted_count}."
                )

            if persisted_total != total_imported:
                raise CommandError(
                    f"Post-import amount mismatch: expected {total_imported}, "
                    f"found {persisted_total}."
                )

            # Mark the source staging rows as loaded.
            loaded_count = batch.staging_records.filter(
                status="VALID"
            ).update(status="LOADED")

            if loaded_count != batch.valid_rows:
                raise CommandError(
                    f"Expected to mark {batch.valid_rows} staging rows as LOADED, "
                    f"but updated {loaded_count}."
                )

            category_metadata = {}

            for category in sorted(source_rows_by_category):
                category_metadata[category] = {
                    "source_rows": source_rows_by_category[category],
                    "financial_records": record_counts_by_category[category],
                    "amount": str(
                        allocation_totals_by_category[category].quantize(CENT)
                    ),
                }

            batch.status = "IMPORTED"
            batch.imported_records = persisted_count
            batch.imported_total = persisted_total
            batch.imported_at = timezone.now()

            import_note = (
                f"Imported {persisted_count} financial records from "
                f"{batch.valid_rows} validated staging rows. "
                f"Combined imported-record total: NGN {persisted_total:,.2f}."
            )

            batch.notes = (
                f"{batch.notes}\n{import_note}".strip()
                if batch.notes else import_note
            )

            batch.save(
                update_fields=[
                    "status",
                    "imported_records",
                    "imported_total",
                    "imported_at",
                    "notes",
                    "updated_at",
                ]
            )

            AuditLog.objects.create(
                user=actor,
                action="IMPORT",
                entity="ImportBatch",
                object_id=str(batch.pk),
                description=(
                    f"Imported approved budget batch {batch.pk}: "
                    f"{batch.title}. Created {persisted_count} financial records."
                ),
                metadata={
                    "batch_id": batch.pk,
                    "imported_by": actor.username,
                    "source_sha256": batch.source_sha256,
                    "fiscal_year": 2025,
                    "record_type": "APPROVED_BUDGET",
                    "staging_rows": batch.valid_rows,
                    "financial_records": persisted_count,
                    "imported_total": str(persisted_total),
                    "category_summary": category_metadata,
                },
            )

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("2025 BUDGET IMPORT COMPLETED"))
        self.stdout.write(f"Batch ID: {batch.pk}")
        self.stdout.write(f"Batch status: {batch.status}")
        self.stdout.write(f"Financial records created: {persisted_count:,}")
        self.stdout.write(f"Staging rows marked LOADED: {loaded_count:,}")
        self.stdout.write(f"Imported-record total: NGN {persisted_total:,.2f}")
        self.stdout.write(f"Imported by: {actor.username}")
        self.stdout.write("Audit log: IMPORT recorded")
