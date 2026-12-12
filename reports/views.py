import csv
from decimal import Decimal
from io import BytesIO

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Sum, Q
from django.http import HttpResponse, HttpResponseForbidden
from django.shortcuts import render
from governance.models import AuditLog

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from accounts.models import UserProfile
from budget.models import (
    FiscalYear,
    FinancialRecord,
    MDA,
    Programme,
    FundingSource,
)


REPORT_ROLES = {"ADMIN", "ANALYST", "APPROVER"}

CATEGORY_LABELS = {
    "PERSONNEL": "Personnel Expenditure",
    "OVERHEAD": "Overhead Expenditure",
    "CAPITAL_EXPENDITURE": "Capital Expenditure",
    "REVENUE": "Recurrent Revenue",
    "CAPITAL_RECEIPTS": "Capital Receipts",
}


def get_user_role(user):
    """Return the assigned application role, or None for unprofiled users."""
    if user.is_superuser:
        return "ADMIN"
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return None


def has_report_access(user):
    """Allow superusers and authorized internal reporting roles."""
    return bool(user.is_superuser or get_user_role(user) in REPORT_ROLES)
def safe_export_text(value):
    """Protect spreadsheet exports against formula injection."""
    if value is None:
        return ""

    value = str(value)

    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value

    return value


def build_export_row(record, excel=False):
    """Build one export row from a financial record."""

    amount = (
        record.amount
        if excel
        else format(record.amount, "f")
    )

    return [
        record.id,
        record.fiscal_year.year,
        safe_export_text(record.get_record_type_display()),
        safe_export_text(record.mda.code if record.mda else ""),
        safe_export_text(record.mda.name if record.mda else ""),
        safe_export_text(
            record.economic_code.code if record.economic_code else ""
        ),
        safe_export_text(
            record.economic_code.name if record.economic_code else ""
        ),
        safe_export_text(record.get_record_category_display()),
        safe_export_text(record.source_description),
        safe_export_text(
            record.programme.code if record.programme else ""
        ),
        safe_export_text(
            record.programme.name if record.programme else ""
        ),
        safe_export_text(
            record.funding_source.code if record.funding_source else ""
        ),
        safe_export_text(
            record.funding_source.name if record.funding_source else ""
        ),
        amount,
        safe_export_text(record.description),
        safe_export_text(record.source_file),
        safe_export_text(record.source_sheet),
        record.source_row,
        safe_export_text(record.fingerprint),
    ]


def export_budget_records(
    request,
    records,
    selected_year,
    export_format,
    applied_filters,
):
    """Export filtered budget records and record the export in the audit log."""

    headers = [
        "Record ID",
        "Fiscal Year",
        "Record Type",
        "MDA Code",
        "MDA Name",
        "Economic Code",
        "Economic Description",
        "Budget Category",
        "Source Description",
        "Programme Code",
        "Programme Name",
        "Funding Source Code",
        "Funding Source Name",
        "Amount (NGN)",
        "Description",
        "Source File",
        "Source Sheet",
        "Source Row",
        "Fingerprint",
    ]

    ordered_records = records.order_by(
        "mda__name",
        "economic_code__code",
        "id",
    )

    year_label = (
        selected_year
        if selected_year.isdigit()
        else "filtered"
    )

    record_count = ordered_records.count()

    total_amount = (
        ordered_records.aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    def record_export_activity():
        AuditLog.objects.create(
            user=request.user,
            action="EXPORT",
            entity="BudgetReport",
            description=(
                f"Exported FY {year_label} approved budget report "
                f"as {export_format.upper()}. "
                f"{record_count} records; "
                f"total amount NGN {total_amount}."
            ),
            ip_address=request.META.get("REMOTE_ADDR"),
            metadata={
                "export_format": export_format,
                "fiscal_year": year_label,
                "record_count": record_count,
                "total_amount": str(total_amount),
                "filters": applied_filters,
            },
        )

    if export_format == "csv":
        response = HttpResponse(
            content_type="text/csv; charset=utf-8"
        )

        response["Content-Disposition"] = (
            f'attachment; filename="zamfara_budget_report_{year_label}.csv"'
        )

        response.write("\ufeff")

        writer = csv.writer(response)
        writer.writerow(headers)

        for record in ordered_records.iterator(chunk_size=1000):
            writer.writerow(build_export_row(record))

        record_export_activity()
        return response

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Approved Budget"

    sheet.append(headers)

    header_fill = PatternFill(
        fill_type="solid",
        fgColor="101D3B",
    )

    header_font = Font(
        bold=True,
        color="FFFFFF",
    )

    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(
            horizontal="center",
            vertical="center",
            wrap_text=True,
        )

    sheet.row_dimensions[1].height = 32

    for record in ordered_records.iterator(chunk_size=1000):
        sheet.append(build_export_row(record, excel=True))

        amount_cell = sheet.cell(
            row=sheet.max_row,
            column=14,
        )
        amount_cell.number_format = '#,##0.00'

    column_widths = [
        12, 12, 20, 16, 38, 16, 38, 28, 38,
        16, 32, 18, 32, 20, 35, 30, 20, 14, 66,
    ]

    for index, width in enumerate(column_widths, start=1):
        sheet.column_dimensions[
            sheet.cell(row=1, column=index).column_letter
        ].width = width

    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    sheet.sheet_view.showGridLines = False

    output = BytesIO()
    workbook.save(output)
    output.seek(0)

    response = HttpResponse(
        output.getvalue(),
        content_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    )

    response["Content-Disposition"] = (
        f'attachment; filename="zamfara_budget_report_{year_label}.xlsx"'
    )

    record_export_activity()
    return response

@login_required
def budget_report(request):
    if not has_report_access(request.user):
        return HttpResponseForbidden(
            "You do not have permission to access budget reports."
        )

    fiscal_years = FiscalYear.objects.order_by("-year")
    selected_year = request.GET.get("year", "").strip()

    if not selected_year and fiscal_years.exists():
        selected_year = str(fiscal_years.first().year)

    records = FinancialRecord.objects.filter(
        record_type="APPROVED_BUDGET"
    ).select_related(
        "fiscal_year",
        "mda",
        "economic_code",
        "programme",
        "funding_source",
    )

    if selected_year:
        records = records.filter(fiscal_year__year=selected_year)
    else:
        records = records.none()

    # Apply report filters.
    mda_id = request.GET.get("mda", "").strip()
    code = request.GET.get("code", "").strip()
    category = request.GET.get("category", "").strip()
    programme_id = request.GET.get("programme", "").strip()
    funding_id = request.GET.get("funding", "").strip()

    if mda_id:
        records = records.filter(mda_id=mda_id)

    if code:
        records = records.filter(
            Q(economic_code__code__icontains=code)
            | Q(economic_code__name__icontains=code)
        )

    if category in CATEGORY_LABELS:
        records = records.filter(record_category=category)

    if programme_id:
        records = records.filter(programme_id=programme_id)

    if funding_id:
        records = records.filter(funding_source_id=funding_id)

    # Export all records matching the selected report filters.
    export_format = request.GET.get("export", "").lower()

    if export_format in ("csv", "xlsx"):
        return export_budget_records(
            request,
            records,
            selected_year,
            export_format,
            {
                "mda": mda_id or "ALL",
                "economic_code_or_name": code[:100],
                "category": category or "ALL",
                "programme": programme_id or "ALL",
                "funding_source": funding_id or "ALL",
            },
        )
    # Calculate category totals from the filtered records.
    category_totals = {}

    for key, label in CATEGORY_LABELS.items():
        amount = records.filter(
            record_category=key
        ).aggregate(total=Sum("amount"))["total"] or Decimal("0.00")

        category_totals[key] = {
            "label": label,
            "amount": amount,
        }

    expenditure_total = sum(
        category_totals[key]["amount"]
        for key in (
            "PERSONNEL",
            "OVERHEAD",
            "CAPITAL_EXPENDITURE",
        )
    )

    receipts_total = (
        category_totals["REVENUE"]["amount"]
        + category_totals["CAPITAL_RECEIPTS"]["amount"]
    )

    # FY2026 official statewide approved budget reconciliation.
    # Preserve the imported financial records and their calculated totals.
    # Only show this reconciliation for the complete, unfiltered dataset.
    is_unfiltered_2026 = (
        str(selected_year) == "2026"
        and not any((
            mda_id,
            code,
            category,
            programme_id,
            funding_id,
        ))
    )

    official_approved_budget = None
    budget_rounding_difference = None

    if is_unfiltered_2026:
        official_approved_budget = Decimal("871337000000.00")
        budget_rounding_difference = (
            official_approved_budget - expenditure_total
        )

    # Group the filtered records by MDA.
    mda_reports_queryset = (
        records.filter(mda__isnull=False)
        .values("mda_id", "mda__code", "mda__name")
        .annotate(total_amount=Sum("amount"))
        .order_by("mda__name")
    )

    # Paginate the MDA breakdown: 25 MDAs per page.
    mda_paginator = Paginator(mda_reports_queryset, 25)
    mda_page_obj = mda_paginator.get_page(request.GET.get("mda_page"))

    # Paginate the detailed budget records: 50 records per page.
    paginator = Paginator(
        records.order_by("mda__name", "economic_code__code", "id"),
        50
    )
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "fiscal_years": fiscal_years,
        "selected_year": selected_year,
        "mdas": MDA.objects.order_by("name"),
        "programmes": Programme.objects.order_by("name"),
        "funding_sources": FundingSource.objects.order_by("name"),
        "categories": FinancialRecord.CATEGORY_CHOICES,
        "selected_mda": mda_id,
        "selected_code": code,
        "selected_category": category,
        "selected_programme": programme_id,
        "selected_funding": funding_id,
        "category_totals": category_totals,
        "expenditure_total": expenditure_total,
        "official_approved_budget": official_approved_budget,
        "budget_rounding_difference": budget_rounding_difference,
        "receipts_total": receipts_total,
        "record_count": records.count(),
        "mda_page_obj": mda_page_obj,
        "mda_count": mda_paginator.count,
        "page_obj": page_obj,
        "reporting_period_supported": False,
        "can_access_admin": bool(request.user.is_staff),
        "can_manage_publications": bool(
            request.user.is_superuser
            or get_user_role(request.user) in {"ADMIN", "DATA_OFFICER", "APPROVER"}
        ),
    }

    return render(request, "reports/budget_report.html", context)