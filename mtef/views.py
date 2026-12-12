from django.http import FileResponse, HttpResponseForbidden, Http404
from mtef.models import MacroeconomicAssumption
from mtef.forms import MacroeconomicAssumptionForm
from django.shortcuts import get_object_or_404
from django.contrib.auth.decorators import permission_required
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.db import transaction, IntegrityError
from django.shortcuts import redirect, get_object_or_404

from .forms import MTEFFrameworkForm

from django.contrib.auth.decorators import login_required
from django.shortcuts import render

from .models import MTEFFramework, MTEFDocument
from .forms import MTEFDocumentForm


def _user_role(user):
    if user.is_superuser:
        return "ADMIN"
    try:
        return user.profile.role
    except Exception:
        return None


@login_required
def mtef_dashboard(request):
    frameworks = MTEFFramework.objects.select_related(
        "created_by"
    ).order_by("-start_year", "-created_at")

    context = {
        "page_title": "Medium-Term Expenditure Framework",
        "frameworks": frameworks,
        "total_frameworks": frameworks.count(),
        "draft_frameworks": frameworks.filter(
            status="DRAFT"
        ).count(),
        "review_frameworks": frameworks.filter(
            status="UNDER_REVIEW"
        ).count(),
        "approved_frameworks": frameworks.filter(
            status="APPROVED"
        ).count(),
        "public_documents_url": "/mtef/public-documents/",
    }

    return render(
        request,
        "mtef/dashboard.html",
        context,
    )



@login_required
@permission_required(
    "mtef.add_mtefframework",
    raise_exception=True
)
def create_framework(request):
    """
    Create a new three-year MTEF planning framework.

    Only authorised users can create frameworks.
    New frameworks always begin in DRAFT status.
    """

    if request.method == "POST":
        form = MTEFFrameworkForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                framework = form.save(commit=False)

                framework.created_by = request.user
                framework.status = "DRAFT"

                framework.full_clean()
                framework.save()

            return redirect("mtef:dashboard")

    else:
        form = MTEFFrameworkForm()

    context = {
        "page_title": "Create MTEF Framework",
        "form": form,
    }

    return render(
        request,
        "mtef/framework_form.html",
        context
    )





def _official_mtef_workspace_context(framework):
    """Prepare source-traceable official EFU-FSP-BPS data for the detail page."""
    source = getattr(framework, "official_source_data", None) or {}

    def percentage(value):
        if value is None:
            return None
        try:
            return float(value) * 100
        except (TypeError, ValueError):
            return None

    macro_rows = []
    for original in source.get("macro_assumptions", []):
        row = dict(original)
        row["national_inflation_pct"] = percentage(row.get("national_inflation_rate"))
        row["national_gdp_growth_pct"] = percentage(row.get("national_gdp_growth_rate"))
        row["state_inflation_pct"] = percentage(row.get("state_inflation_rate"))
        row["state_gdp_growth_pct"] = percentage(row.get("state_gdp_growth_rate"))
        macro_rows.append(row)

    fiscal_lines = source.get("fiscal_framework_lines", [])
    fiscal_years = sorted({int(row["fiscal_year"]) for row in fiscal_lines})
    fiscal_groups = []
    for year in fiscal_years:
        fiscal_groups.append({
            "year": year,
            "lines": [row for row in fiscal_lines if int(row["fiscal_year"]) == year],
        })

    sector_rows = source.get("sector_allocations", [])
    sector_years = sorted({int(row["fiscal_year"]) for row in sector_rows})
    sector_groups = []
    for year in sector_years:
        year_rows = [row for row in sector_rows if int(row["fiscal_year"]) == year]
        categories = sorted({row.get("category", "OTHER") for row in year_rows})
        category_groups = []
        for category in categories:
            rows = [dict(row) for row in year_rows if row.get("category", "OTHER") == category]
            for row in rows:
                share = row.get("share")
                try:
                    row["share_pct"] = float(share) * 100 if share is not None else None
                except (TypeError, ValueError):
                    row["share_pct"] = None
            category_groups.append({"category": category, "rows": rows})
        sector_groups.append({"year": year, "categories": category_groups})

    sector_summary_rows = []
    for summary in source.get("sector_sheet_summaries", []):
        for year_text, values in (summary.get("years") or {}).items():
            sector_summary_rows.append({
                "year": int(year_text),
                "sheet": summary.get("sheet", ""),
                "category": summary.get("category", ""),
                **values,
            })

    return {
        "official_source_available": bool(source),
        "official_source_workbook": source.get("source_workbook", ""),
        "official_source_document": source.get("source_document", ""),
        "official_macro_rows": macro_rows,
        "official_fiscal_groups": fiscal_groups,
        "official_sector_groups": sector_groups,
        "official_sector_summary_rows": sector_summary_rows,
        "official_quality_issues": source.get("quality_issues", []),
        "official_source_fiscal_risks": source.get("fiscal_risks", []),
    }


@login_required
def framework_detail(request, pk):
    framework = get_object_or_404(MTEFFramework, pk=pk)

    assumptions = {
        item.fiscal_year: item
        for item in framework.macroeconomic_assumptions.all()
    }

    assumption_rows = []

    for year in range(
        framework.start_year,
        framework.end_year + 1
    ):
        assumption = assumptions.get(year)

        assumption_rows.append({
            "year": year,
            "assumption": assumption,
            "entered": assumption is not None,
        })

    context = {
        "framework": framework,
        "assumption_rows": assumption_rows,
        "documents": framework.documents.all(),
        "can_upload_documents": request.user.has_perm("mtef.add_mtefdocument") or request.user.is_superuser,
        "can_publish_documents": request.user.is_superuser or _user_role(request.user) == "ADMIN",
        "page_title": framework.title,
    }
    context.update(_official_mtef_workspace_context(framework))


    return render(
        request,
        "mtef/framework_detail.html",
        context
    )


@login_required
@permission_required(
    "mtef.add_macroeconomicassumption",
    raise_exception=True
)
def create_macroeconomic_assumption(request, framework_id):
    """
    Create annual macroeconomic assumptions for a draft MTEF.

    Only authorised users can create assumptions.
    Approved and other non-draft frameworks are protected.
    """

    framework = get_object_or_404(
        MTEFFramework,
        pk=framework_id
    )

    if framework.status != "DRAFT":
        return HttpResponseForbidden(
            "Macroeconomic assumptions can only be added "
            "to a draft MTEF framework."
        )

    if request.method == "POST":
        form = MacroeconomicAssumptionForm(
            request.POST,
            framework=framework
        )

        if form.is_valid():
            fiscal_year = form.cleaned_data["fiscal_year"]

            if MacroeconomicAssumption.objects.filter(
                framework=framework,
                fiscal_year=fiscal_year
            ).exists():
                form.add_error(
                    "fiscal_year",
                    "Macroeconomic assumptions already exist "
                    "for this fiscal year."
                )
            else:
                try:
                    with transaction.atomic():
                        # Recheck framework status within the transaction.
                        locked_framework = (
                            MTEFFramework.objects
                            .select_for_update()
                            .get(pk=framework.pk)
                        )

                        if locked_framework.status != "DRAFT":
                            return HttpResponseForbidden(
                                "This MTEF framework is no longer "
                                "in draft status."
                            )

                        assumption = form.save(commit=False)
                        assumption.framework = locked_framework
                        assumption.full_clean()
                        assumption.save()

                    return redirect(
                        "mtef:framework_detail",
                        pk=framework.pk
                    )

                except IntegrityError:
                    form.add_error(
                        "fiscal_year",
                        "An assumption record already exists "
                        "for this fiscal year."
                    )

    else:
        requested_year = request.GET.get("year", "").strip()

        initial = {}

        if requested_year.isdigit():
            year = int(requested_year)

            if framework.start_year <= year <= framework.end_year:
                already_entered = MacroeconomicAssumption.objects.filter(
                    framework=framework,
                    fiscal_year=year
                ).exists()

                if not already_entered:
                    initial["fiscal_year"] = year

        form = MacroeconomicAssumptionForm(
            framework=framework,
            initial=initial
        )

    context = {
        "page_title": "Add Macroeconomic Assumptions",
        "framework": framework,
        "form": form,
    }

    return render(
        request,
        "mtef/assumption_form.html",
        context
    )


@login_required
def upload_mtef_document(request, framework_id):
    framework = get_object_or_404(MTEFFramework, pk=framework_id)
    if not (request.user.is_superuser or request.user.has_perm("mtef.add_mtefdocument")):
        return HttpResponseForbidden("You do not have permission to upload MTEF documents.")
    if request.method == "POST":
        form = MTEFDocumentForm(request.POST, request.FILES)
        if form.is_valid():
            document = form.save(commit=False)
            document.framework = framework
            document.uploaded_by = request.user
            if _user_role(request.user) != "ADMIN":
                document.is_public = False
            document.full_clean()
            document.save()
            from governance.models import AuditLog
            AuditLog.objects.create(
                user=request.user, action="CREATE", entity="MTEFDocument",
                object_id=str(document.pk),
                description=f"Uploaded MTEF document '{document.title}' for {framework.start_year}-{framework.end_year}.",
                metadata={"framework_id": framework.pk, "document_id": document.pk, "is_public": document.is_public},
            )
            return redirect("mtef:framework_detail", pk=framework.pk)
    else:
        form = MTEFDocumentForm()
    return render(request, "mtef/document_form.html", {"framework": framework, "form": form, "page_title": "Upload MTEF Document", "can_publish_documents": _user_role(request.user) == "ADMIN"})


@login_required
@require_POST
def mtef_document_visibility(request, framework_id, document_id):
    if _user_role(request.user) != "ADMIN":
        return HttpResponseForbidden("Only a system administrator can change MTEF document visibility.")
    framework = get_object_or_404(MTEFFramework, pk=framework_id)
    document = get_object_or_404(MTEFDocument, pk=document_id, framework=framework)
    new_visibility = not document.is_public
    if new_visibility and framework.status != "APPROVED":
        messages.error(request, "A document can be made public only after its MTEF planning period is approved.")
        return redirect("mtef:framework_detail", pk=framework.pk)
    document.is_public = new_visibility
    document.save(update_fields=["is_public"])
    from governance.models import AuditLog
    AuditLog.objects.create(
        user=request.user, action="UPDATE", entity="MTEFDocument", object_id=str(document.pk),
        description=f"Changed public visibility for MTEF document '{document.title}' to {document.is_public}.",
        metadata={"framework_id": framework.pk, "document_id": document.pk, "is_public": document.is_public},
    )
    messages.success(request, "MTEF document visibility updated.")
    return redirect("mtef:framework_detail", pk=framework.pk)


def public_mtef_documents(request):
    documents = MTEFDocument.objects.filter(
        is_public=True, framework__status="APPROVED"
    ).select_related("framework").order_by("-framework__start_year", "-created_at")
    return render(request, "mtef/public_documents.html", {"documents": documents})


def public_mtef_document_download(request, document_id):
    document = get_object_or_404(
        MTEFDocument.objects.select_related("framework"),
        pk=document_id, is_public=True, framework__status="APPROVED"
    )
    return FileResponse(
        document.file.open("rb"), as_attachment=True,
        filename=document.file.name.rsplit("/", 1)[-1]
    )
