from decimal import Decimal

from django.db.models import Sum

from .models import (
    MTEFRevenueProjection,
    MTEFExpenditureCeiling,
)


ZERO = Decimal("0.00")


def calculate_fiscal_projection(framework, fiscal_year):
    """
    Calculate the annual fiscal position of an MTEF framework.

    This function reads saved projections without modifying them.
    """

    if framework.pk is None:
        raise ValueError(
            "The MTEF framework must be saved before "
            "calculating its fiscal projections."
        )

    if not (
        framework.start_year
        <= fiscal_year
        <= framework.end_year
    ):
        raise ValueError(
            "Fiscal year is outside the MTEF planning period."
        )

    revenue_records = MTEFRevenueProjection.objects.filter(
        framework=framework,
        fiscal_year=fiscal_year,
    )

    expenditure_records = MTEFExpenditureCeiling.objects.filter(
        framework=framework,
        fiscal_year=fiscal_year,
    )

    total_revenue = (
        revenue_records.aggregate(
            total=Sum("projected_amount")
        )["total"] or ZERO
    )

    category_totals = {}

    for category in (
        "PERSONNEL",
        "OVERHEAD",
        "CAPITAL",
    ):
        category_totals[category] = (
            expenditure_records.filter(
                expenditure_category=category
            ).aggregate(
                total=Sum("ceiling_amount")
            )["total"] or ZERO
        )

    personnel = category_totals["PERSONNEL"]
    overhead = category_totals["OVERHEAD"]
    capital = category_totals["CAPITAL"]

    total_expenditure = personnel + overhead + capital

    fiscal_balance = total_revenue - total_expenditure

    financing_gap = max(
        total_expenditure - total_revenue,
        ZERO,
    )

    return {
        "fiscal_year": fiscal_year,
        "total_revenue": total_revenue,
        "personnel_expenditure": personnel,
        "overhead_expenditure": overhead,
        "capital_expenditure": capital,
        "total_expenditure": total_expenditure,
        "fiscal_balance": fiscal_balance,
        "financing_gap": financing_gap,
    }


def calculate_three_year_framework(framework):
    """
    Calculate fiscal projections for all three MTEF years.
    """

    return [
        calculate_fiscal_projection(
            framework,
            fiscal_year,
        )
        for fiscal_year in range(
            framework.start_year,
            framework.end_year + 1,
        )
    ]
