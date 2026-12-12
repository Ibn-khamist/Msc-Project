
import csv
from io import BytesIO, StringIO
from decimal import Decimal

import openpyxl

from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User

from accounts.models import UserProfile
from budget.models import FiscalYear, FinancialRecord
from governance.models import AuditLog


class BudgetReportTests(TestCase):

    def setUp(self):
        # Create authorised reporting user.
        self.analyst = User.objects.create_user(
            username="reportanalyst",
            password="Analyst-Password-123!",
        )

        UserProfile.objects.create(
            user=self.analyst,
            role="ANALYST",
        )

        # Create an unauthorised reporting user.
        self.data_officer = User.objects.create_user(
            username="reportofficer",
            password="Officer-Password-123!",
        )

        UserProfile.objects.create(
            user=self.data_officer,
            role="DATA_OFFICER",
        )

        self.client.force_login(self.analyst)

        self.url = reverse("budget_report")

        # Create two fiscal years.
        self.year_2026 = FiscalYear.objects.create(year=2026)
        self.year_2025 = FiscalYear.objects.create(year=2025)

        # Create FY 2026 personnel allocation.
        self.personnel_record = FinancialRecord.objects.create(
            fiscal_year=self.year_2026,
            record_type="APPROVED_BUDGET",
            record_category="PERSONNEL",
            amount=Decimal("1000000.00"),
            fingerprint="a" * 64,
            description="Personnel allocation",
        )

        # Create FY 2026 overhead allocation.
        self.overhead_record = FinancialRecord.objects.create(
            fiscal_year=self.year_2026,
            record_type="APPROVED_BUDGET",
            record_category="OVERHEAD",
            amount=Decimal("500000.00"),
            fingerprint="b" * 64,
            description="Overhead allocation",
        )

        # Create an FY 2025 record that should not appear
        # in the default FY 2026 report.
        self.previous_year_record = FinancialRecord.objects.create(
            fiscal_year=self.year_2025,
            record_type="APPROVED_BUDGET",
            record_category="PERSONNEL",
            amount=Decimal("250000.00"),
            fingerprint="c" * 64,
            description="Previous year allocation",
        )

    # ---------------------------------------------------------
    # REPORT ACCESS
    # ---------------------------------------------------------

    def test_authorised_analyst_can_access_reports(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)

    def test_data_officer_cannot_access_reports(self):
        self.client.force_login(self.data_officer)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    # ---------------------------------------------------------
    # REPORT FILTERING
    # ---------------------------------------------------------

    def test_default_report_uses_latest_fiscal_year(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["selected_year"],
            "2026",
        )
        self.assertEqual(
            response.context["record_count"],
            2,
        )

    def test_category_filter_returns_matching_records(self):
        response = self.client.get(
            self.url,
            {
                "year": "2026",
                "category": "PERSONNEL",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["record_count"],
            1,
        )
        self.assertEqual(
            response.context["category_totals"]["PERSONNEL"]["amount"],
            Decimal("1000000.00"),
        )

    def test_previous_fiscal_year_filter(self):
        response = self.client.get(
            self.url,
            {"year": "2025"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.context["record_count"],
            1,
        )

    # ---------------------------------------------------------
    # CSV EXPORT
    # ---------------------------------------------------------

    def test_csv_export_contains_all_filtered_records(self):
        response = self.client.get(
            self.url,
            {
                "year": "2026",
                "export": "csv",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response["Content-Type"])
        self.assertIn(".csv", response["Content-Disposition"])

        content = response.content.decode("utf-8-sig")

        rows = list(
            csv.DictReader(StringIO(content))
        )

        self.assertEqual(len(rows), 2)

        exported_amounts = sum(
            (
                Decimal(row["Amount (NGN)"])
                for row in rows
            ),
            Decimal("0.00"),
        )

        self.assertEqual(
            exported_amounts,
            Decimal("1500000.00"),
        )

    def test_csv_export_applies_category_filter(self):
        response = self.client.get(
            self.url,
            {
                "year": "2026",
                "category": "PERSONNEL",
                "export": "csv",
            },
        )

        content = response.content.decode("utf-8-sig")

        rows = list(
            csv.DictReader(StringIO(content))
        )

        self.assertEqual(len(rows), 1)
        self.assertEqual(
            Decimal(rows[0]["Amount (NGN)"]),
            Decimal("1000000.00"),
        )

    # ---------------------------------------------------------
    # EXCEL EXPORT
    # ---------------------------------------------------------

    def test_excel_export_contains_all_filtered_records(self):
        response = self.client.get(
            self.url,
            {
                "year": "2026",
                "export": "xlsx",
            },
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "spreadsheetml.sheet",
            response["Content-Type"],
        )

        self.assertIn(
            ".xlsx",
            response["Content-Disposition"],
        )

        workbook = openpyxl.load_workbook(
            BytesIO(response.content),
            read_only=True,
            data_only=True,
        )

        sheet = workbook["Approved Budget"]

        rows = list(
            sheet.iter_rows(values_only=True)
        )

        headers = rows[0]
        data_rows = rows[1:]

        amount_index = headers.index("Amount (NGN)")

        self.assertEqual(len(data_rows), 2)

        exported_total = sum(
            (
                Decimal(str(row[amount_index]))
                for row in data_rows
            ),
            Decimal("0.00"),
        )

        self.assertEqual(
            exported_total,
            Decimal("1500000.00"),
        )

        workbook.close()

    # ---------------------------------------------------------
    # EXPORT AUDIT
    # ---------------------------------------------------------

    def test_csv_export_is_recorded_in_audit_log(self):
        self.client.get(
            self.url,
            {
                "year": "2026",
                "export": "csv",
            },
        )

        audit = AuditLog.objects.filter(
            action="EXPORT",
            entity="BudgetReport",
            user=self.analyst,
        ).first()

        self.assertIsNotNone(audit)
        self.assertEqual(
            audit.metadata["export_format"],
            "csv",
        )
        self.assertEqual(
            audit.metadata["record_count"],
            2,
        )
        self.assertEqual(
            Decimal(audit.metadata["total_amount"]),
            Decimal("1500000.00"),
        )

    def test_excel_export_is_recorded_in_audit_log(self):
        self.client.get(
            self.url,
            {
                "year": "2026",
                "export": "xlsx",
            },
        )

        audit = AuditLog.objects.filter(
            action="EXPORT",
            entity="BudgetReport",
            user=self.analyst,
        ).first()

        self.assertIsNotNone(audit)
        self.assertEqual(
            audit.metadata["export_format"],
            "xlsx",
        )
