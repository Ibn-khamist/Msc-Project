from decimal import Decimal
import hashlib

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import UserProfile
from budget.models import FinancialRecord, FiscalYear, MDA


class InternalBudgetWorkspaceTests(TestCase):
    def setUp(self):
        self.year = FiscalYear.objects.create(year=2026)
        self.mda = MDA.objects.create(
            code="MDA001",
            name="Ministry of Test Administration",
        )

        self.analyst = User.objects.create_user(
            username="core_analyst",
            password="Test-Analyst-Password-2026!",
        )
        UserProfile.objects.create(user=self.analyst, role="ANALYST")

        self.data_officer = User.objects.create_user(
            username="core_officer",
            password="Test-Officer-Password-2026!",
        )
        UserProfile.objects.create(user=self.data_officer, role="DATA_OFFICER")

        self.public_user = User.objects.create_user(
            username="core_public",
            password="Test-Public-Password-2026!",
        )
        UserProfile.objects.create(user=self.public_user, role="PUBLIC")

        self.admin = User.objects.create_superuser(
            username="core_admin",
            email="core-admin@test.local",
            password="Test-Admin-Password-2026!",
        )

        records = [
            ("PERSONNEL", Decimal("100.00")),
            ("OVERHEAD", Decimal("200.00")),
            ("CAPITAL_EXPENDITURE", Decimal("300.00")),
            ("REVENUE", Decimal("400.00")),
            ("CAPITAL_RECEIPTS", Decimal("500.00")),
        ]
        for index, (category, amount) in enumerate(records, start=1):
            FinancialRecord.objects.create(
                fiscal_year=self.year,
                mda=self.mda,
                record_type="APPROVED_BUDGET",
                record_category=category,
                amount=amount,
                fingerprint=hashlib.sha256(f"core-test-{index}".encode()).hexdigest(),
                source_file="core-test.xlsx",
                source_sheet="Test",
                source_row=index + 1,
            )

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response.url)

    def test_internal_analyst_can_view_dashboard_and_mda(self):
        self.client.force_login(self.analyst)

        dashboard = self.client.get(reverse("dashboard"), {"year": "2026"})
        mda_detail = self.client.get(
            reverse("mda_detail", kwargs={"mda_id": self.mda.pk}),
            {"year": "2026"},
        )

        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(mda_detail.status_code, 200)
        self.assertTrue(dashboard.context["can_view_reports"])
        self.assertFalse(dashboard.context["can_manage_publications"])
        self.assertFalse(dashboard.context["can_access_admin"])

    def test_data_officer_can_view_internal_budget_workspace(self):
        self.client.force_login(self.data_officer)
        response = self.client.get(reverse("dashboard"), {"year": "2026"})

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["can_view_reports"])
        self.assertTrue(response.context["can_manage_publications"])

    def test_public_role_cannot_access_internal_dashboard(self):
        self.client.force_login(self.public_user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 403)

    def test_public_role_cannot_access_internal_mda_details(self):
        self.client.force_login(self.public_user)

        response = self.client.get(
            reverse("mda_detail", kwargs={"mda_id": self.mda.pk})
        )

        self.assertEqual(response.status_code, 403)

    def test_superuser_without_profile_can_access_workspace(self):
        self.client.force_login(self.admin)

        response = self.client.get(reverse("dashboard"), {"year": "2026"})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["can_access_admin"])
        self.assertTrue(response.context["can_view_reports"])
        self.assertTrue(response.context["can_manage_publications"])

    def test_dashboard_calculates_receipts_and_expenditure_separately(self):
        self.client.force_login(self.analyst)

        response = self.client.get(reverse("dashboard"), {"year": "2026"})

        self.assertEqual(response.status_code, 200)
        totals = response.context["state_totals"]
        self.assertEqual(totals["expenditure"], Decimal("600.00"))
        self.assertEqual(totals["receipts"], Decimal("900.00"))

    def test_mda_detail_calculates_category_totals_and_shares(self):
        self.client.force_login(self.analyst)

        response = self.client.get(
            reverse("mda_detail", kwargs={"mda_id": self.mda.pk}),
            {"year": "2026"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_expenditure"], Decimal("600.00"))
        self.assertEqual(response.context["total_receipts"], Decimal("900.00"))
        self.assertEqual(response.context["budget_share"], Decimal("100.00"))
