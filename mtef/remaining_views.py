
import csv

from django.contrib.auth.decorators import (
    login_required,
    permission_required,
)
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import (
    HttpResponse,
    HttpResponseForbidden,
)
from django.shortcuts import (
    get_object_or_404,
    redirect,
    render,
)

from .models import (
    MTEFFramework,
    MTEFRevenueProjection,
    MTEFExpenditureCeiling,
)
from .remaining_forms import (
    RevenueProjectionForm,
    ExpenditureCeilingForm,
)


def _draft_required(framework):
    return framework.status == "DRAFT"


def _initial_year(request, framework):
    value = request.GET.get("year", "").strip()

    if value.isdigit():
        year = int(value)

        if framework.start_year <= year <= framework.end_year:
            return {"fiscal_year": year}

    return {}


def _save_framework_record(
    request,
    framework,
    form_class,
    model_class,
    template_name,
    title,
):
    if not _draft_required(framework):
        return HttpResponseForbidden(
            "Only draft MTEF frameworks may be modified."
        )

    if request.method == "POST":
        form = form_class(
            request.POST,
            framework=framework,
        )

        if form.is_valid():
            try:
                with transaction.atomic():
                    locked = MTEFFramework.objects.select_for_update().get(
                        pk=framework.pk
                    )

                    if not _draft_required(locked):
                        return HttpResponseForbidden(
                            "Framework is no longer in draft status."
                        )

                    record = form.save(commit=False)
                    record.framework = locked
                    record.full_clean()
                    record.save()

                return redirect(
                    "mtef:remaining_fiscal_summary",
                    pk=framework.pk,
                )

            except IntegrityError:
                form.add_error(
                    None,
                    "This record already exists or violates "
                    "a database constraint."
                )

    else:
        form = form_class(
            framework=framework,
            initial=_initial_year(request, framework),
        )

    return render(
        request,
        template_name,
        {
            "framework": framework,
            "form": form,
            "page_title": title,
        },
    )


@login_required
@permission_required(
    "mtef.add_mtefrevenueprojection",
    raise_exception=True,
)
def add_revenue_projection(request, pk):
    framework = get_object_or_404(
        MTEFFramework,
        pk=pk,
    )

    return _save_framework_record(
        request,
        framework,
        RevenueProjectionForm,
        MTEFRevenueProjection,
        "mtef/revenue_projection_form.html",
        "Add Revenue Projection",
    )


@login_required
@permission_required(
    "mtef.add_mtefexpenditureceiling",
    raise_exception=True,
)
def add_expenditure_ceiling(request, pk):
    framework = get_object_or_404(
        MTEFFramework,
        pk=pk,
    )

    return _save_framework_record(
        request,
        framework,
        ExpenditureCeilingForm,
        MTEFExpenditureCeiling,
        "mtef/expenditure_ceiling_form.html",
        "Add Expenditure Ceiling",
    )


def _summary_data(framework):
    revenue = list(
        MTEFRevenueProjection.objects.filter(
            framework=framework,
        )
        .values("fiscal_year", "revenue_category")
        .annotate(total=Sum("projected_amount"))
        .order_by("fiscal_year", "revenue_category")
    )

    expenditure = list(
        MTEFExpenditureCeiling.objects.filter(
            framework=framework,
        )
        .values("fiscal_year", "expenditure_category")
        .annotate(total=Sum("ceiling_amount"))
        .order_by("fiscal_year", "expenditure_category")
    )

    rows = []

    for year in range(
        framework.start_year,
        framework.end_year + 1,
    ):
        year_revenue = sum(
            (
                item["total"]
                for item in revenue
                if item["fiscal_year"] == year
            ),
            start=0,
        )

        year_expenditure = sum(
            (
                item["total"]
                for item in expenditure
                if item["fiscal_year"] == year
            ),
            start=0,
        )

        rows.append({
            "year": year,
            "revenue": year_revenue,
            "expenditure": year_expenditure,
            "balance": year_revenue - year_expenditure,
            "revenue_entered": any(
                item["fiscal_year"] == year
                for item in revenue
            ),
            "expenditure_entered": any(
                item["fiscal_year"] == year
                for item in expenditure
            ),
        })

    return {
        "rows": rows,
        "revenue_breakdown": revenue,
        "expenditure_breakdown": expenditure,
        "total_revenue": sum(
            (row["revenue"] for row in rows),
            start=0,
        ),
        "total_expenditure": sum(
            (row["expenditure"] for row in rows),
            start=0,
        ),
    }


@login_required
def fiscal_summary(request, pk):
    framework = get_object_or_404(
        MTEFFramework,
        pk=pk,
    )

    data = _summary_data(framework)

    return render(
        request,
        "mtef/fiscal_summary.html",
        {
            "framework": framework,
            "page_title": "MTEF Fiscal Summary",
            **data,
        },
    )


@login_required
def export_fiscal_summary(request, pk):
    framework = get_object_or_404(
        MTEFFramework,
        pk=pk,
    )

    data = _summary_data(framework)

    response = HttpResponse(
        content_type="text/csv; charset=utf-8"
    )

    response["Content-Disposition"] = (
        'attachment; filename="mtef_fiscal_summary_'
        f'{framework.start_year}_{framework.end_year}.csv"'
    )

    writer = csv.writer(response)

    writer.writerow([
        "Fiscal Year",
        "Projected Revenue (NGN)",
        "Expenditure Ceiling (NGN)",
        "Indicative Balance (NGN)",
        "Revenue Data Entered",
        "Expenditure Data Entered",
    ])

    for row in data["rows"]:
        writer.writerow([
            row["year"],
            row["revenue"],
            row["expenditure"],
            row["balance"],
            "Yes" if row["revenue_entered"] else "No",
            "Yes" if row["expenditure_entered"] else "No",
        ])

    return response
