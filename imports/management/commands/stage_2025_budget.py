
from pathlib import Path
from decimal import Decimal
import hashlib

from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.core.files.storage import default_storage
from django.db import transaction
from django.contrib.auth import get_user_model
from accounts.models import UserProfile
from governance.models import AuditLog

from openpyxl import load_workbook

from budget.models import (
    MDA,
    MDAHistoricalCode,
    EconomicCode,
    FundingSource,
    Programme,
    FinancialRecord,
)
from imports.models import ImportBatch, StagingRecord

from .preview_2026_budget import (
    SHEETS,
    cell,
    clean_text,
    clean_code,
    parse_amount,
    file_sha256,
)


class Command(BaseCommand):
    help = (
        "Validate and stage the 2025 Zamfara approved budget workbook. "
        "Does not create FinancialRecord entries."
    )
    def resolve_actor(self, username):
        """Validate the user responsible for staging the budget workbook."""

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
                    "Only ADMIN and DATA_OFFICER users can stage budget imports."
                )

        return actor

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-id",
            type=int,
            default=4,
            help="Existing FY2025 budget import batch ID.",
        )
        parser.add_argument(
            "--file",
            type=str,
            default=str(
                Path(settings.BASE_DIR)
                / "data"
                / "source"
                / "Zamfara State 2025 Approved Original Budget.xlsx"
            ),
        )

        parser.add_argument(
            "--apply",
            action="store_true",
            help="Save the workbook and create the import batch and staging records.",
        )

        parser.add_argument(
            "--actor",
            type=str,
            help="Username of the authorised user performing the staging.",
        )

    def handle(self, *args, **options):
        file_path = Path(options["file"])
        apply_changes = options["apply"]

        actor = None

        if apply_changes:
            actor = self.resolve_actor(options.get("actor"))

        if not file_path.exists():
            raise CommandError(f"Workbook not found: {file_path}")

        if not settings.MEDIA_ROOT:
            raise CommandError("MEDIA_ROOT is not configured.")

        workbook_hash = file_sha256(file_path)

        self.stdout.write(f"Source workbook: {file_path}")
        self.stdout.write(f"SHA-256: {workbook_hash}")

        # Verify the existing FY2025 import batch.
        batch_id = options["batch_id"]

        try:
            existing_batch = ImportBatch.objects.get(pk=batch_id)
        except ImportBatch.DoesNotExist:
            raise CommandError(
                f"Import batch {batch_id} does not exist."
            )

        if existing_batch.title != "Zamfara State 2025 Approved Original Budget":
            raise CommandError(
                "The selected batch is not the expected FY2025 budget batch."
            )

        if existing_batch.status != "UPLOADED":
            raise CommandError(
                f"Batch {batch_id} has status {existing_batch.status}; expected UPLOADED."
            )

        if existing_batch.staging_records.exists():
            raise CommandError(
                f"Batch {batch_id} already contains staging records."
            )

        stored_hash = hashlib.sha256()

        with existing_batch.file.open("rb") as source:
            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                stored_hash.update(chunk)

        if stored_hash.hexdigest() != workbook_hash:
            raise CommandError(
                "The source workbook does not match the uploaded batch file."
            )

        self.stdout.write(
            f"Verified existing FY2025 Import Batch ID: {existing_batch.pk}"
        )

        self.stdout.write("Loading official database references...")

        mda_refs = {
            obj.code: obj.name
            for obj in MDA.objects.all()
        }

        # Load FY2025 historical MDA mappings.
        historical_mda_refs = {
            item.historical_code: {
                "current_code": item.mda.code,
                "historical_name": item.historical_name,
            }
            for item in MDAHistoricalCode.objects.select_related(
                "mda"
            ).filter(fiscal_year__year=2025)
        }

        self.stdout.write(
            f"FY2025 historical MDA mappings loaded: {len(historical_mda_refs)}"
        )

        economic_refs = {
            obj.code: obj.name
            for obj in EconomicCode.objects.all()
        }

        funding_refs = {
            obj.code: obj.name
            for obj in FundingSource.objects.all()
        }

        programme_refs = {
            obj.code: obj.name
            for obj in Programme.objects.all()
        }

        if not all([mda_refs, economic_refs, funding_refs, programme_refs]):
            raise CommandError(
                "One or more reference tables are empty. "
                "Load the official reference data first."
            )

        existing_fingerprints = set(
            FinancialRecord.objects.values_list("fingerprint", flat=True)
        )

        try:
            workbook = load_workbook(
                filename=file_path,
                read_only=True,
                data_only=True,
            )
        except Exception as exc:
            raise CommandError(f"Could not open workbook: {exc}")

        missing_sheets = [
            name for name in SHEETS
            if name not in workbook.sheetnames
        ]

        if missing_sheets:
            workbook.close()
            raise CommandError(
                "Missing expected worksheet(s): "
                + ", ".join(missing_sheets)
            )

        total_rows = 0
        valid_rows = 0
        invalid_rows = 0
        duplicate_rows = 0
        zero_rows = 0
        blank_rows = 0

        category_totals = {}
        staging_objects = []
        errors_to_show = []

        self.stdout.write("Validating source rows...")

        for sheet_name, config in SHEETS.items():
            worksheet = workbook[sheet_name]
            sheet_total = Decimal("0.00")

            for row_number, row in enumerate(
                worksheet.iter_rows(values_only=True),
                start=1,
            ):
                if row_number == 1:
                    continue

                total_rows += 1

                amount_value = cell(row, config["amount"])

                relevant_indexes = [
                    value
                    for key, value in config.items()
                    if isinstance(value, int)
                ]

                for pair in config.get("funding_pairs", []):
                    relevant_indexes.extend(pair)

                if not any(
                    clean_text(cell(row, index))
                    for index in relevant_indexes
                ):
                    blank_rows += 1
                    continue

                try:
                    amount = parse_amount(amount_value)
                except ValueError as exc:
                    amount = None
                    errors = [str(exc)]
                else:
                    errors = []

                # Zero-value rows are counted but not staged.
                if amount == Decimal("0.00"):
                    zero_rows += 1
                    continue

                fingerprint_source = (
                    f"{workbook_hash}|{sheet_name}|{row_number}"
                )
                fingerprint = hashlib.sha256(
                    fingerprint_source.encode("utf-8")
                ).hexdigest()

                if fingerprint in existing_fingerprints:
                    duplicate_rows += 1
                    continue

                category = config["category"]

                mda_code = clean_code(
                    cell(row, config.get("mda_code"))
                )
                economic_code = clean_code(
                    cell(row, config.get("economic_code"))
                )

                programme_original = clean_code(
                    cell(row, config.get("programme_code"))
                )

                # Keep the original full programme code, but use its
                # first six characters to match the official reference.
                programme_code = (
                    programme_original[:6]
                    if programme_original
                    else ""
                )

                historical_mapping = historical_mda_refs.get(mda_code)

                if historical_mapping:
                    resolved_mda_code = historical_mapping["current_code"]
                else:
                    resolved_mda_code = mda_code

                if resolved_mda_code not in mda_refs:
                    errors.append(
                        f"MDA code not found in reference table: {mda_code}"
                    )

                if economic_code not in economic_refs:
                    errors.append(
                        f"Economic code not found in reference table: "
                        f"{economic_code}"
                    )

                if programme_original and programme_code not in programme_refs:
                    errors.append(
                        f"Programme code not found: {programme_code}"
                    )

                allocations = []

                if "funding_pairs" in config:
                    allocation_total = Decimal("0.00")

                    for code_index, amount_index in config["funding_pairs"]:
                        funding_code = clean_code(
                            cell(row, code_index)
                        )
                        funding_amount_value = cell(row, amount_index)

                        if not funding_code and funding_amount_value is None:
                            continue

                        if not funding_code:
                            errors.append(
                                "A capital funding allocation has no funding code."
                            )
                            continue

                        if funding_code not in funding_refs:
                            errors.append(
                                f"Funding code not found: {funding_code}"
                            )
                            continue

                        try:
                            funding_amount = parse_amount(
                                funding_amount_value
                            )
                        except ValueError as exc:
                            errors.append(
                                f"Invalid funding allocation for "
                                f"{funding_code}: {exc}"
                            )
                            continue

                        if funding_amount <= Decimal("0.00"):
                            errors.append(
                                f"Funding allocation must be positive: "
                                f"{funding_code}"
                            )
                            continue

                        allocation_total += funding_amount

                        allocations.append({
                            "code": funding_code,
                            "name": funding_refs[funding_code],
                            "amount": str(funding_amount),
                        })

                    if not allocations:
                        errors.append(
                            "Capital expenditure has no valid funding allocation."
                        )

                    if allocation_total != amount:
                        errors.append(
                            f"Capital funding allocations total "
                            f"{allocation_total}, but source amount is {amount}."
                        )

                else:
                    funding_code = clean_code(
                        cell(row, config.get("funding_code"))
                    )

                    if funding_code not in funding_refs:
                        errors.append(
                            f"Funding code not found: {funding_code}"
                        )
                    else:
                        allocations.append({
                            "code": funding_code,
                            "name": funding_refs[funding_code],
                            "amount": str(amount) if amount is not None else None,
                        })

                description = clean_text(
                    cell(row, config.get("description"))
                )

                raw_data = {
                    "record_category": category,
                    "amount": str(amount) if amount is not None else None,
                    "mda_code": mda_code,
                    "resolved_mda_code": resolved_mda_code,
                    "mda_name_original": (
                        historical_mapping["historical_name"]
                        if historical_mapping
                        else mda_refs.get(mda_code, "")
                    ),
                    "mda_name": mda_refs.get(resolved_mda_code, ""),
                    "economic_code": economic_code,
                    "economic_name": economic_refs.get(economic_code, ""),
                    "programme_code_original": programme_original,
                    "programme_code": programme_code,
                    "programme_name": programme_refs.get(programme_code, ""),
                    "funding_allocations": allocations,
                    "description": description,
                    "source_file": file_path.name,
                    "source_sheet": sheet_name,
                    "source_row": row_number,
                    "fingerprint": fingerprint,
                }

                if errors:
                    invalid_rows += 1
                    status = "INVALID"

                    if len(errors_to_show) < 30:
                        errors_to_show.append(
                            f"{sheet_name}, row {row_number}: "
                            + "; ".join(errors)
                        )
                else:
                    valid_rows += 1
                    status = "VALID"
                    sheet_total += amount

                staging_objects.append(
                    StagingRecord(
                        source_sheet=sheet_name,
                        row_number=row_number,
                        raw_data=raw_data,
                        validation_errors=errors,
                        status=status,
                    )
                )

            category_totals[config["category"]] = (
                category_totals.get(
                    config["category"],
                    Decimal("0.00"),
                )
                + sheet_total
            )

        workbook.close()

        self.stdout.write("")
        self.stdout.write("========== STAGING VALIDATION SUMMARY ==========")

        self.stdout.write(f"Total source rows: {total_rows:,}")
        self.stdout.write(f"Valid rows:        {valid_rows:,}")
        self.stdout.write(f"Invalid rows:      {invalid_rows:,}")
        self.stdout.write(f"Duplicate rows:    {duplicate_rows:,}")
        self.stdout.write(f"Zero-value rows:   {zero_rows:,}")
        self.stdout.write(f"Blank rows:        {blank_rows:,}")

        self.stdout.write("")
        self.stdout.write("CATEGORY TOTALS")

        for category, total in category_totals.items():
            self.stdout.write(
                f"{category:25} NGN {total:,.2f}"
            )

        self.stdout.write("")

        if total_rows != (
            valid_rows
            + invalid_rows
            + duplicate_rows
            + zero_rows
            + blank_rows
        ):
            raise CommandError(
                "Row reconciliation failed. Do not stage this workbook."
            )

        if errors_to_show:
            self.stdout.write(
                self.style.WARNING("Validation errors (up to 30):")
            )
            for error in errors_to_show:
                self.stdout.write(f" - {error}")

        # Do not apply staging when validation problems exist.
        if options["apply"] and (invalid_rows > 0 or duplicate_rows > 0):
            raise CommandError(
                "Staging blocked: "
                f"{invalid_rows} invalid rows and "
                f"{duplicate_rows} duplicate rows. "
                "Review the dry-run report before applying."
            )

        if not options["apply"]:
            self.stdout.write("")
            self.stdout.write(
                self.style.WARNING(
                    "DRY RUN ONLY: No import batch or staging records were created."
                )
            )
            self.stdout.write(
                "Run again with --apply only after reviewing this summary."
            )
            return

        self.stdout.write("")
        self.stdout.write("Saving import batch and staging records...")

        batch = None

        try:
            with transaction.atomic():
                # Lock and update the existing FY2025 batch.
                batch = ImportBatch.objects.select_for_update().get(
                    pk=existing_batch.pk
                )

                if batch.status != "UPLOADED":
                    raise CommandError(
                        "Batch status changed before staging."
                    )

                if batch.staging_records.exists():
                    raise CommandError(
                        "Batch already contains staging records."
                    )

                batch.source_sha256 = workbook_hash
                batch.status = "PROCESSING"
                batch.total_rows = total_rows
                batch.valid_rows = valid_rows
                batch.invalid_rows = invalid_rows
                batch.duplicate_rows = duplicate_rows
                batch.zero_rows = zero_rows
                batch.blank_rows = blank_rows
                batch.imported_records = 0
                batch.imported_total = Decimal("0.00")
                batch.notes = (
                    "FY2025 Approved Original Budget staging. "
                    "No FinancialRecord entries created."
                )

                batch.save()

                for record in staging_objects:
                    record.batch = batch

                StagingRecord.objects.bulk_create(
                    staging_objects,
                    batch_size=500,
                )

                batch.status = "VALIDATED"
                batch.save(update_fields=["status", "updated_at"])
                # Record the update to the existing FY2025 batch.
                AuditLog.objects.create(
                    user=actor,
                    action="UPDATE",
                    entity="ImportBatch",
                    object_id=str(batch.pk),
                    description=(
                        f"Updated existing FY2025 budget batch {batch.pk}: "
                        f"{batch.title}."
                    ),
                    metadata={
                        "batch_id": batch.pk,
                        "source_sha256": workbook_hash,
                        "source_file": file_path.name,
                        "total_rows": total_rows,
                    },
                )

                # Record successful validation and staging.
                AuditLog.objects.create(
                    user=actor,
                    action="VALIDATE",
                    entity="ImportBatch",
                    object_id=str(batch.pk),
                    description=(
                        f"Validated and staged budget batch {batch.pk}: "
                        f"{valid_rows} valid rows, "
                        f"{invalid_rows} invalid rows, "
                        f"{duplicate_rows} duplicate rows."
                    ),
                    metadata={
                        "batch_id": batch.pk,
                        "total_rows": total_rows,
                        "valid_rows": valid_rows,
                        "invalid_rows": invalid_rows,
                        "duplicate_rows": duplicate_rows,
                        "zero_rows": zero_rows,
                        "blank_rows": blank_rows,
                    },
                )

        except Exception as exc:

            raise CommandError(
                f"Staging failed. Database transaction rolled back: {exc}"
            )

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS("BUDGET STAGING COMPLETED")
        )
        self.stdout.write(f"Import Batch ID: {batch.pk}")
        self.stdout.write(f"Batch status: {batch.status}")
        self.stdout.write(f"Workbook stored at: {batch.file.name}")
        self.stdout.write(
            f"Staging records created: {len(staging_objects):,}"
        )
        self.stdout.write(
            "Financial records created: 0"
        )
