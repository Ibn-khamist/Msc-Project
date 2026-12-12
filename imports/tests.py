
from django.test import TestCase
from django.contrib.auth.models import User
from django.core.management.base import CommandError

from accounts.models import UserProfile
from imports.models import ImportBatch

from imports.management.commands.stage_2026_budget import (
    Command as StageBudgetCommand,
)

from imports.management.commands.approve_2026_budget import (
    Command as ApproveBudgetCommand,
)

from imports.management.commands.import_2026_budget import (
    Command as ImportBudgetCommand,
)


class ImportOperatorTests(TestCase):

    def setUp(self):
        # System administrator.
        self.admin = User.objects.create_superuser(
            username="testadmin",
            email="admin@test.local",
            password="Admin-Test-Password-123!",
        )

        # Data officer.
        self.officer = User.objects.create_user(
            username="testofficer",
            password="Officer-Test-Password-123!",
        )

        UserProfile.objects.create(
            user=self.officer,
            role="DATA_OFFICER",
        )

        # Independent approver.
        self.approver = User.objects.create_user(
            username="testapprover",
            password="Approver-Test-Password-123!",
        )

        UserProfile.objects.create(
            user=self.approver,
            role="APPROVER",
        )

        # Analyst: not authorised to stage or import.
        self.analyst = User.objects.create_user(
            username="testanalyst",
            password="Analyst-Test-Password-123!",
        )

        UserProfile.objects.create(
            user=self.analyst,
            role="ANALYST",
        )

        self.stage_command = StageBudgetCommand()
        self.import_command = ImportBudgetCommand()
        self.approve_command = ApproveBudgetCommand()

    # ---------------------------------------------------------
    # STAGING PERMISSIONS
    # ---------------------------------------------------------

    def test_data_officer_can_stage_budget(self):
        actor = self.stage_command.resolve_actor("testofficer")

        self.assertEqual(actor, self.officer)

    def test_analyst_cannot_stage_budget(self):
        with self.assertRaises(CommandError):
            self.stage_command.resolve_actor("testanalyst")

    def test_missing_staging_actor_is_rejected(self):
        with self.assertRaises(CommandError):
            self.stage_command.resolve_actor(None)

    # ---------------------------------------------------------
    # FINANCIAL IMPORT PERMISSIONS
    # ---------------------------------------------------------

    def test_data_officer_can_import_budget(self):
        actor = self.import_command.resolve_actor("testofficer")

        self.assertEqual(actor, self.officer)

    def test_analyst_cannot_import_budget(self):
        with self.assertRaises(CommandError):
            self.import_command.resolve_actor("testanalyst")

    def test_missing_import_actor_is_rejected(self):
        with self.assertRaises(CommandError):
            self.import_command.resolve_actor(None)

    # ---------------------------------------------------------
    # ADMINISTRATOR PERMISSIONS
    # ---------------------------------------------------------

    def test_superuser_can_stage_and_import(self):
        staging_actor = self.stage_command.resolve_actor("testadmin")
        import_actor = self.import_command.resolve_actor("testadmin")

        self.assertEqual(staging_actor, self.admin)
        self.assertEqual(import_actor, self.admin)

    # ---------------------------------------------------------
    # APPROVAL PERMISSIONS
    # ---------------------------------------------------------

    def test_analyst_cannot_approve_import_batch(self):
        with self.assertRaises(CommandError) as error:
            self.approve_command.handle(
                batch_id=999,
                actor="testanalyst",
            )

        self.assertIn(
            "APPROVER",
            str(error.exception),
        )

    def test_inactive_approver_cannot_approve_batch(self):
        inactive_approver = User.objects.create_user(
            username="inactiveapprover",
            password="Inactive-Password-123!",
            is_active=False,
        )

        UserProfile.objects.create(
            user=inactive_approver,
            role="APPROVER",
        )

        with self.assertRaises(CommandError) as error:
            self.approve_command.handle(
                batch_id=999,
                actor="inactiveapprover",
            )

        self.assertIn(
            "does not exist",
            str(error.exception),
        )

    # ---------------------------------------------------------
    # SEPARATION OF DUTIES
    # ---------------------------------------------------------

    def test_uploader_cannot_approve_own_batch(self):
        batch = ImportBatch.objects.create(
            title="Automated test budget batch",
            source_type="BUDGET",
            file="imports/test-workbook.xlsx",
            status="VALIDATED",
            uploaded_by=self.approver,
        )

        with self.assertRaises(CommandError) as error:
            self.approve_command.handle(
                batch_id=batch.pk,
                actor="testapprover",
            )

        self.assertIn(
            "cannot approve",
            str(error.exception),
        )

        batch.refresh_from_db()

        self.assertEqual(batch.status, "VALIDATED")

    def test_independent_approver_passes_self_approval_check(self):
        batch = ImportBatch.objects.create(
            title="Independent approval test batch",
            source_type="BUDGET",
            file="imports/nonexistent-test-workbook.xlsx",
            status="VALIDATED",
            uploaded_by=self.officer,
        )

        with self.assertRaises(CommandError) as error:
            self.approve_command.handle(
                batch_id=batch.pk,
                actor="testapprover",
            )

        # The test workbook does not exist, but the important
        # point is that the independent approver passed the
        # separation-of-duties check.
        self.assertIn(
            "cannot be found",
            str(error.exception),
        )

        batch.refresh_from_db()

        self.assertEqual(batch.status, "VALIDATED")


class BrowserBudgetUploadTests(TestCase):
    def setUp(self):
        self.officer = User.objects.create_user(
            username="browserofficer", password="Officer-Password-123!"
        )
        UserProfile.objects.create(user=self.officer, role="DATA_OFFICER")
        self.analyst = User.objects.create_user(
            username="browseranalyst", password="Analyst-Password-123!"
        )
        UserProfile.objects.create(user=self.analyst, role="ANALYST")

    def test_data_officer_can_open_browser_upload_page(self):
        self.client.force_login(self.officer)
        response = self.client.get("/imports/upload/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upload New Budget")

    def test_analyst_cannot_open_browser_upload_page(self):
        self.client.force_login(self.analyst)
        response = self.client.get("/imports/upload/")
        self.assertEqual(response.status_code, 403)

    def test_non_excel_file_is_rejected_before_batch_creation(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.officer)
        response = self.client.post("/imports/upload/", {
            "title": "Invalid upload test",
            "fiscal_year": "2027",
            "budget_file": SimpleUploadedFile("budget.pdf", b"%PDF-test", content_type="application/pdf"),
        }, follow=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(ImportBatch.objects.count(), 0)
        self.assertContains(response, "Excel workbooks only")
