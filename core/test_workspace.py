from decimal import Decimal
import hashlib

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from budget.models import FinancialRecord, FiscalYear, MDA
from governance.models import AuditLog
from imports.models import ImportBatch, StagingRecord


class MTEFWorkspacePagesTests(TestCase):
    def setUp(self):
        self.year = FiscalYear.objects.create(year=2026)
        self.mda = MDA.objects.create(code="MDA-W01", name="Ministry of Workspace Tests")
        self.admin = User.objects.create_superuser(
            username="workspace_admin", email="workspace-admin@test.local",
            password="Workspace-Admin-Test-2026!",
        )
        self.officer = User.objects.create_user(
            username="workspace_officer", password="Workspace-Officer-Test-2026!"
        )
        UserProfile.objects.create(user=self.officer, role="DATA_OFFICER")
        self.analyst = User.objects.create_user(
            username="workspace_analyst", password="Workspace-Analyst-Test-2026!"
        )
        UserProfile.objects.create(user=self.analyst, role="ANALYST")
        self.approver = User.objects.create_user(
            username="workspace_approver", password="Workspace-Approver-Test-2026!"
        )
        UserProfile.objects.create(user=self.approver, role="APPROVER")
        self.record = FinancialRecord.objects.create(
            fiscal_year=self.year, mda=self.mda,
            record_type="APPROVED_BUDGET", record_category="PERSONNEL",
            amount=Decimal("123456.78"), description="Workspace test personnel allocation",
            fingerprint=hashlib.sha256(b"workspace-record-001").hexdigest(),
        )
        self.batch = ImportBatch.objects.create(
            title="Workspace test budget batch", source_type="BUDGET",
            file="imports/workspace-test.xlsx", status="IMPORTED",
            total_rows=1, valid_rows=1, imported_records=1,
        )
        self.staging = StagingRecord.objects.create(
            batch=self.batch, source_sheet="Personnel", row_number=2,
            raw_data={"description": "Test row"}, status="LOADED",
        )
        AuditLog.objects.create(
            user=self.admin, action="IMPORT", entity="ImportBatch",
            object_id=str(self.batch.pk), description="Workspace test import event",
        )

    def test_data_officer_can_view_import_batches(self):
        self.client.force_login(self.officer)
        response = self.client.get(reverse("import_batch_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Workspace test budget batch")

    def test_analyst_cannot_view_import_processing_workspace(self):
        self.client.force_login(self.analyst)
        self.assertEqual(self.client.get(reverse("import_batch_list")).status_code, 403)

    def test_batch_detail_displays_staging_rows(self):
        self.client.force_login(self.officer)
        response = self.client.get(reverse("import_batch_detail", kwargs={"pk": self.batch.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Personnel")
        self.assertContains(response, "Test row")

    def test_analyst_can_filter_financial_records(self):
        self.client.force_login(self.analyst)
        response = self.client.get(reverse("financial_record_list"), {"year": "2026", "category": "PERSONNEL"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "123,456.78")
        self.assertContains(response, "Ministry of Workspace Tests")

    def test_mda_directory_links_to_mda_details(self):
        self.client.force_login(self.analyst)
        response = self.client.get(reverse("mda_directory"), {"year": "2026"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "MDA-W01")
        self.assertContains(response, reverse("mda_detail", kwargs={"mda_id": self.mda.pk}))

    def test_fiscal_year_workspace_displays_approved_totals(self):
        self.client.force_login(self.analyst)
        response = self.client.get(reverse("fiscal_year_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "2026")
        self.assertContains(response, "₦123,456.78")

    def test_audit_log_is_available_to_approver(self):
        self.client.force_login(self.approver)
        response = self.client.get(reverse("audit_log_list"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Workspace test import event")

    def test_analyst_cannot_view_audit_log(self):
        self.client.force_login(self.analyst)
        self.assertEqual(self.client.get(reverse("audit_log_list")).status_code, 403)

    def test_admin_can_view_user_management(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("user_management"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "workspace_officer")
        self.assertContains(response, "Data Officer")

    def test_analyst_cannot_view_user_management(self):
        self.client.force_login(self.analyst)
        self.assertEqual(self.client.get(reverse("user_management")).status_code, 403)

    def test_dashboard_navigation_uses_application_routes_not_admin_lists(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("dashboard"), {"year": "2026"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, reverse("import_batch_list"))
        self.assertContains(response, reverse("financial_record_list"))
        self.assertContains(response, reverse("audit_log_list"))
        self.assertNotContains(response, 'href="/admin/imports/importbatch/"')
