from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, render
from django.http import HttpResponseForbidden

from accounts.models import UserProfile

from budget.models import FinancialRecord, FiscalYear, MDA
from imports.models import ImportBatch
from governance.models import AuditLog


ZERO = Decimal("0.00")

# Only internal project roles may use the authenticated budget workspace.
# Public access is provided separately through the read-only publication portal.
DASHBOARD_ROLES = {"ADMIN", "DATA_OFFICER", "ANALYST", "APPROVER"}
REPORT_ROLES = {"ADMIN", "ANALYST", "APPROVER"}
PUBLICATION_ROLES = {"ADMIN", "DATA_OFFICER", "APPROVER"}


def profile_role(user):
    """Return a user's assigned application role, if a profile exists."""
    if user.is_superuser:
        return "ADMIN"
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return None


def dashboard_navigation_permissions(user):
    """Build the role-aware navigation flags used by dashboard templates."""
    role = profile_role(user)
    return {
        "can_access_admin": bool(user.is_staff),
        "can_view_reports": bool(user.is_superuser or role in REPORT_ROLES),
        "can_manage_publications": bool(
            user.is_superuser or role in PUBLICATION_ROLES
        ),
    }

EXPENDITURE_CATEGORIES = [
    "PERSONNEL",
    "OVERHEAD",
    "CAPITAL_EXPENDITURE",
]

RECEIPT_CATEGORIES = [
    "REVENUE",
    "CAPITAL_RECEIPTS",
]

CATEGORY_LABELS = {
    "PERSONNEL": "Personnel",
    "OVERHEAD": "Overhead",
    "CAPITAL_EXPENDITURE": "Capital Expenditure",
    "REVENUE": "Recurrent Revenue",
    "CAPITAL_RECEIPTS": "Capital Receipts",
}


def resolve_fiscal_year(request):
    """
    Select the fiscal year from the URL query string.
    Default to the latest year that has approved budget records.
    """
    years = FiscalYear.objects.order_by("-year")

    latest_with_budget = (
        FiscalYear.objects.filter(
            financial_records__record_type="APPROVED_BUDGET"
        )
        .distinct()
        .order_by("-year")
        .first()
    )

    default_year = latest_with_budget or years.first()

    requested_year = request.GET.get("year", "").strip()

    if requested_year:
        try:
            selected_year = years.filter(year=int(requested_year)).first()
            if selected_year:
                return selected_year
        except (TypeError, ValueError):
            pass

    return default_year


def category_amount(queryset, category):
    return (
        queryset.filter(record_category=category)
        .aggregate(total=Sum("amount"))["total"]
        or ZERO
    )


def expenditure_total(personnel, overhead, capital):
    return personnel + overhead + capital


@login_required
def dashboard(request):
    role = profile_role(request.user)
    if not (request.user.is_superuser or role in DASHBOARD_ROLES):
        return HttpResponseForbidden(
            "Your account does not have access to the internal budget workspace."
        )

    fiscal_year = resolve_fiscal_year(request)

    year_options = FiscalYear.objects.order_by("-year")

    if fiscal_year:
        approved_records = FinancialRecord.objects.filter(
            fiscal_year=fiscal_year,
            record_type="APPROVED_BUDGET",
        )
    else:
        approved_records = FinancialRecord.objects.none()

    # ---------------------------------------------------------
    # STATEWIDE FINANCIAL TOTALS
    # ---------------------------------------------------------
    state_totals = {
        "personnel": category_amount(approved_records, "PERSONNEL"),
        "overhead": category_amount(approved_records, "OVERHEAD"),
        "capital": category_amount(approved_records, "CAPITAL_EXPENDITURE"),
        "revenue": category_amount(approved_records, "REVENUE"),
        "capital_receipts": category_amount(
            approved_records, "CAPITAL_RECEIPTS"
        ),
    }

    state_totals["expenditure"] = expenditure_total(
        state_totals["personnel"],
        state_totals["overhead"],
        state_totals["capital"],
    )

    state_totals["receipts"] = (
        state_totals["revenue"] + state_totals["capital_receipts"]
    )

    # ---------------------------------------------------------
    # MDA AGGREGATION
    # Include ALL registered MDAs, including those with no
    # matching records in the selected year's approved budget.
    # ---------------------------------------------------------
    if fiscal_year:
        approved_filter = Q(
            financial_records__fiscal_year=fiscal_year,
            financial_records__record_type="APPROVED_BUDGET",
        )

        mda_rows = list(
            MDA.objects.all()
            .annotate(
                budget_record_count=Count(
                    "financial_records",
                    filter=approved_filter,
                ),
                personnel_total=Sum(
                    "financial_records__amount",
                    filter=approved_filter
                    & Q(financial_records__record_category="PERSONNEL"),
                ),
                overhead_total=Sum(
                    "financial_records__amount",
                    filter=approved_filter
                    & Q(financial_records__record_category="OVERHEAD"),
                ),
                capital_total=Sum(
                    "financial_records__amount",
                    filter=approved_filter
                    & Q(financial_records__record_category="CAPITAL_EXPENDITURE"),
                ),
                revenue_total=Sum(
                    "financial_records__amount",
                    filter=approved_filter
                    & Q(financial_records__record_category="REVENUE"),
                ),
                capital_receipts_total=Sum(
                    "financial_records__amount",
                    filter=approved_filter
                    & Q(financial_records__record_category="CAPITAL_RECEIPTS"),
                ),
            )
            .order_by("name")
        )
    else:
        mda_rows = list(MDA.objects.all().order_by("name"))

        for item in mda_rows:
            item.budget_record_count = 0
            item.personnel_total = ZERO
            item.overhead_total = ZERO
            item.capital_total = ZERO
            item.revenue_total = ZERO
            item.capital_receipts_total = ZERO

    # Calculate totals and percentage shares for every MDA.
    mdas_with_budget = 0

    for item in mda_rows:
        item.personnel_total = item.personnel_total or ZERO
        item.overhead_total = item.overhead_total or ZERO
        item.capital_total = item.capital_total or ZERO
        item.revenue_total = item.revenue_total or ZERO
        item.capital_receipts_total = item.capital_receipts_total or ZERO

        item.total_expenditure = expenditure_total(
            item.personnel_total,
            item.overhead_total,
            item.capital_total,
        )

        item.total_receipts = (
            item.revenue_total + item.capital_receipts_total
        )

        item.has_budget_data = item.budget_record_count > 0

        if item.has_budget_data:
            mdas_with_budget += 1

        if state_totals["expenditure"] > ZERO:
            item.budget_share = (
                item.total_expenditure
                / state_totals["expenditure"]
                * Decimal("100")
            ).quantize(Decimal("0.01"))
        else:
            item.budget_share = ZERO

    # ---------------------------------------------------------
    # SEARCH AND BUDGET-STATUS FILTERS
    # ---------------------------------------------------------
    search_query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all").strip().lower()

    filtered_mdas = mda_rows

    if search_query:
        search_lower = search_query.casefold()

        filtered_mdas = [
            item for item in filtered_mdas
            if search_lower in item.name.casefold()
            or search_lower in item.code.casefold()
        ]

    if status_filter == "with_data":
        filtered_mdas = [
            item for item in filtered_mdas if item.has_budget_data
        ]
    elif status_filter == "no_data":
        filtered_mdas = [
            item for item in filtered_mdas if not item.has_budget_data
        ]
    else:
        status_filter = "all"

    paginator = Paginator(filtered_mdas, 25)
    page_obj = paginator.get_page(request.GET.get("page"))

    # ---------------------------------------------------------
    # TOP 10 MDAs FOR THE BAR CHART
    # ---------------------------------------------------------
    top_mdas = sorted(
        [item for item in mda_rows if item.total_expenditure > ZERO],
        key=lambda item: item.total_expenditure,
        reverse=True,
    )[:10]

    dashboard_charts = {
        "expenditure_labels": [
            "Personnel",
            "Overhead",
            "Capital Expenditure",
        ],
        "expenditure_values": [
            str(state_totals["personnel"]),
            str(state_totals["overhead"]),
            str(state_totals["capital"]),
        ],
        "receipt_labels": [
            "Recurrent Revenue",
            "Capital Receipts",
        ],
        "receipt_values": [
            str(state_totals["revenue"]),
            str(state_totals["capital_receipts"]),
        ],
        "mda_labels": [
            f"{item.code} - {item.name}" for item in top_mdas
        ],
        "mda_values": [
            str(item.total_expenditure) for item in top_mdas
        ],
    }

    context = {
        "selected_year": fiscal_year,
        "year_options": year_options,

        "state_totals": state_totals,
        "total_mdas": len(mda_rows),
        "mdas_with_budget": mdas_with_budget,
        "mdas_without_budget": len(mda_rows) - mdas_with_budget,
        "budget_record_count": approved_records.count(),

        "page_obj": page_obj,
        "mda_rows": page_obj.object_list,
        "search_query": search_query,
        "status_filter": status_filter,

        "dashboard_charts": dashboard_charts,

        # Existing dashboard information is preserved.
        "total_fiscal_years": FiscalYear.objects.count(),
        "total_records": FinancialRecord.objects.count(),
        "total_imports": ImportBatch.objects.count(),
        "mtef_projection": FinancialRecord.objects.filter(
            record_type="MTEF_PROJECTION"
        ).aggregate(total=Sum("amount"))["total"] or ZERO,
        "actual_revenue": FinancialRecord.objects.filter(
            record_type="ACTUAL_REVENUE"
        ).aggregate(total=Sum("amount"))["total"] or ZERO,
        "actual_expenditure": FinancialRecord.objects.filter(
            record_type="ACTUAL_EXPENDITURE"
        ).aggregate(total=Sum("amount"))["total"] or ZERO,
        "proposed_budget": FinancialRecord.objects.filter(
            record_type="PROPOSED_BUDGET"
        ).aggregate(total=Sum("amount"))["total"] or ZERO,

        "recent_imports": ImportBatch.objects.order_by("-created_at")[:5],
        "recent_activities": AuditLog.objects.select_related(
            "user"
        ).order_by("-created_at")[:6],
        **dashboard_navigation_permissions(request.user),
    }

    return render(request, "core/dashboard.html", context)


@login_required
def mda_detail(request, mda_id):
    role = profile_role(request.user)
    if not (request.user.is_superuser or role in DASHBOARD_ROLES):
        return HttpResponseForbidden(
            "Your account does not have access to internal MDA budget details."
        )

    mda = get_object_or_404(MDA, pk=mda_id)
    fiscal_year = resolve_fiscal_year(request)
    year_options = FiscalYear.objects.order_by("-year")

    if fiscal_year:
        all_records = FinancialRecord.objects.filter(
            fiscal_year=fiscal_year,
            record_type="APPROVED_BUDGET",
            mda=mda,
        )
    else:
        all_records = FinancialRecord.objects.none()

    # Category totals are calculated independently of table filters.
    totals = {
        category: category_amount(all_records, category)
        for category in CATEGORY_LABELS
    }

    total_expenditure = expenditure_total(
        totals["PERSONNEL"],
        totals["OVERHEAD"],
        totals["CAPITAL_EXPENDITURE"],
    )

    total_receipts = (
        totals["REVENUE"] + totals["CAPITAL_RECEIPTS"]
    )

    # Statewide expenditure provides the denominator for MDA share.
    if fiscal_year:
        statewide_records = FinancialRecord.objects.filter(
            fiscal_year=fiscal_year,
            record_type="APPROVED_BUDGET",
        )
    else:
        statewide_records = FinancialRecord.objects.none()

    statewide_expenditure = (
        category_amount(statewide_records, "PERSONNEL")
        + category_amount(statewide_records, "OVERHEAD")
        + category_amount(statewide_records, "CAPITAL_EXPENDITURE")
    )

    if statewide_expenditure > ZERO:
        budget_share = (
            total_expenditure
            / statewide_expenditure
            * Decimal("100")
        ).quantize(Decimal("0.01"))
    else:
        budget_share = ZERO

    # ---------------------------------------------------------
    # DETAIL TABLE FILTERS
    # FR07: query by year, MDA and economic code.
    # Period filtering is not available until period data exists.
    # ---------------------------------------------------------
    economic_code_query = request.GET.get("code", "").strip()
    category_filter = request.GET.get("category", "").strip()

    detail_records = all_records.select_related(
        "economic_code",
        "programme",
        "funding_source",
    )

    if economic_code_query:
        detail_records = detail_records.filter(
            economic_code__code__icontains=economic_code_query
        )

    if category_filter in CATEGORY_LABELS:
        detail_records = detail_records.filter(
            record_category=category_filter
        )
    else:
        category_filter = ""

    detail_records = detail_records.order_by(
        "record_category",
        "economic_code__code",
        "source_row",
        "id",
    )

    paginator = Paginator(detail_records, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Programme and funding-source breakdowns.
    programme_breakdown = (
        all_records.filter(programme__isnull=False)
        .values("programme__code", "programme__name")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )

    funding_breakdown = (
        all_records.filter(funding_source__isnull=False)
        .values("funding_source__code", "funding_source__name")
        .annotate(total=Sum("amount"))
        .order_by("-total")
    )

    mda_charts = {
        "expenditure_labels": [
            CATEGORY_LABELS[category]
            for category in EXPENDITURE_CATEGORIES
        ],
        "expenditure_values": [
            str(totals[category])
            for category in EXPENDITURE_CATEGORIES
        ],
        "receipt_labels": [
            CATEGORY_LABELS[category]
            for category in RECEIPT_CATEGORIES
        ],
        "receipt_values": [
            str(totals[category])
            for category in RECEIPT_CATEGORIES
        ],
    }

    context = {
        "mda": mda,
        "selected_year": fiscal_year,
        "year_options": year_options,

        "category_totals": totals,
        "category_labels": CATEGORY_LABELS,
        "total_expenditure": total_expenditure,
        "total_receipts": total_receipts,
        "budget_share": budget_share,
        "budget_record_count": all_records.count(),

        "page_obj": page_obj,
        "detail_records": page_obj.object_list,
        "economic_code_query": economic_code_query,
        "category_filter": category_filter,

        "programme_breakdown": programme_breakdown,
        "funding_breakdown": funding_breakdown,
        "mda_charts": mda_charts,
        **dashboard_navigation_permissions(request.user),
    }

    return render(request, "core/mda_detail.html", context)
