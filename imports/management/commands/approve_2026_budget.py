
import hashlib

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import UserProfile
from imports.models import ImportBatch
from governance.models import AuditLog


class Command(BaseCommand):
    help = "Approve a validated budget import batch."

    def add_arguments(self, parser):
        parser.add_argument(
            "--batch-id",
            type=int,
            required=True,
            help="ID of the validated import batch.",
        )

        parser.add_argument(
            "--actor",
            type=str,
            required=True,
            help="Username of the authorised approver.",
        )

    def handle(self, *args, **options):

        batch_id = options["batch_id"]
        actor_username = options["actor"].strip()

        if not actor_username:
            raise CommandError("An approver username is required.")

        # -----------------------------------------------------
        # 1. Identify and validate the approving user.
        # -----------------------------------------------------

        User = get_user_model()

        actor = User.objects.filter(
            username=actor_username,
            is_active=True,
        ).first()

        if actor is None:
            raise CommandError(
                f"Active user '{actor_username}' does not exist."
            )

        if not actor.is_superuser:
            try:
                role = actor.profile.role
            except UserProfile.DoesNotExist:
                role = None

            if role != "APPROVER":
                raise CommandError(
                    "Only users with the APPROVER role "
                    "can approve budget import batches."
                )

        # -----------------------------------------------------
        # 2. Lock and retrieve the import batch.
        # -----------------------------------------------------

        with transaction.atomic():

            try:
                batch = ImportBatch.objects.select_for_update().get(
                    pk=batch_id
                )
            except ImportBatch.DoesNotExist:
                raise CommandError(
                    f"Import batch {batch_id} does not exist."
                )

            # -------------------------------------------------
            # 3. Enforce separation of duties.
            # -------------------------------------------------

            if batch.uploaded_by_id == actor.id:
                raise CommandError(
                    "The user who staged this batch cannot approve it. "
                    "A different authorised approver is required."
                )

            if batch.status != "VALIDATED":
                raise CommandError(
                    f"Batch status is {batch.status}. "
                    "Only VALIDATED batches can be approved."
                )

            # -------------------------------------------------
            # 4. Verify the original source workbook.
            # -------------------------------------------------

            if not batch.file or not batch.file.name:
                raise CommandError(
                    "The original workbook is not attached to this batch."
                )

            if not batch.file.storage.exists(batch.file.name):
                raise CommandError(
                    "The stored source workbook cannot be found."
                )

            if not batch.source_sha256:
                raise CommandError(
                    "The batch has no recorded source SHA-256 hash."
                )

            digest = hashlib.sha256()

            with batch.file.open("rb") as source_file:
                for chunk in iter(
                    lambda: source_file.read(1024 * 1024),
                    b"",
                ):
                    digest.update(chunk)

            actual_hash = digest.hexdigest()

            if actual_hash != batch.source_sha256:
                raise CommandError(
                    "Source workbook integrity check failed. "
                    "The stored file does not match its original SHA-256 hash."
                )

            # -------------------------------------------------
            # 5. Verify staging record counts.
            # -------------------------------------------------

            staging_total = batch.staging_records.count()

            valid_count = batch.staging_records.filter(
                status="VALID"
            ).count()

            non_valid_count = batch.staging_records.exclude(
                status="VALID"
            ).count()

            if staging_total != batch.valid_rows:
                raise CommandError(
                    f"Staging count mismatch: {staging_total} records found, "
                    f"but batch reports {batch.valid_rows} valid rows."
                )

            if (
                valid_count != batch.valid_rows
                or non_valid_count != 0
            ):
                raise CommandError(
                    "Not all staging records are VALID. "
                    "Approval has been stopped."
                )

            if (
                batch.invalid_rows != 0
                or batch.duplicate_rows != 0
            ):
                raise CommandError(
                    "The batch reports invalid or duplicate rows. "
                    "Approval has been stopped."
                )

            # -------------------------------------------------
            # 6. Reconcile all source row classifications.
            # -------------------------------------------------

            classified_rows = (
                batch.valid_rows
                + batch.invalid_rows
                + batch.duplicate_rows
                + batch.zero_rows
                + batch.blank_rows
            )

            if classified_rows != batch.total_rows:
                raise CommandError(
                    f"Source row reconciliation failed: "
                    f"classified {classified_rows}, "
                    f"but batch reports {batch.total_rows} total rows."
                )

            # -------------------------------------------------
            # 7. Approve the batch.
            # -------------------------------------------------

            approval_note = (
                f"Approved by {actor.username} after staging validation, "
                "row-count reconciliation, and source workbook "
                "SHA-256 verification."
            )

            batch.status = "APPROVED"

            batch.notes = (
                f"{batch.notes}\n{approval_note}".strip()
                if batch.notes
                else approval_note
            )

            batch.save(
                update_fields=[
                    "status",
                    "notes",
                    "updated_at",
                ]
            )

            # -------------------------------------------------
            # 8. Record the approval in the audit log.
            # -------------------------------------------------

            AuditLog.objects.create(
                user=actor,
                action="APPROVE",
                entity="ImportBatch",
                object_id=str(batch.pk),
                description=(
                    f"Approved budget import batch {batch.pk}: "
                    f"{batch.title}. "
                    f"{batch.valid_rows} valid staging records."
                ),
                metadata={
                    "batch_id": batch.pk,
                    "approved_by": actor.username,
                    "source_sha256": batch.source_sha256,
                    "total_rows": batch.total_rows,
                    "valid_rows": batch.valid_rows,
                    "invalid_rows": batch.invalid_rows,
                    "duplicate_rows": batch.duplicate_rows,
                    "zero_rows": batch.zero_rows,
                    "blank_rows": batch.blank_rows,
                },
            )

        # -----------------------------------------------------
        # 9. Display approval confirmation.
        # -----------------------------------------------------

        self.stdout.write(
            self.style.SUCCESS("BUDGET BATCH APPROVED")
        )

        self.stdout.write(f"Batch ID: {batch.pk}")
        self.stdout.write(f"Title: {batch.title}")
        self.stdout.write(f"Status: {batch.status}")
        self.stdout.write(f"Approved by: {actor.username}")
        self.stdout.write(f"Valid staging records: {batch.valid_rows}")
        self.stdout.write(f"SHA-256 verified: {actual_hash}")
        self.stdout.write("Audit log: APPROVE recorded")
        self.stdout.write("Financial records created: 0")
