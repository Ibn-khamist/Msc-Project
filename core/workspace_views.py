import json
from decimal import Decimal
from functools import wraps
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, render, redirect
from django.urls import reverse

from accounts.models import UserProfile
from budget.models import FinancialRecord, FiscalYear, MDA
from governance.models import AuditLog
from imports.models import ImportBatch, StagingRecord


User = get_user_model()
ZERO = Decimal("0.00")
INTERNAL_ROLES = {"ADMIN", "DATA_OFFICER", "ANALYST", "APPROVER"}
IMPORT_ROLES = {"ADMIN", "DATA_OFFICER", "APPROVER"}
AUDIT_ROLES = {"ADMIN", "APPROVER"}
ADMIN_ROLES = {"ADMIN"}
EXPENDITURE_CATEGORIES = ["PERSONNEL", "OVERHEAD", "CAPITAL_EXPENDITURE"]
RECEIPT_CATEGORIES = ["REVENUE", "CAPITAL_RECEIPTS"]


def _role(user):
    if user.is_superuser:
        return "ADMIN"
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return None


def roles_required(*allowed_roles):
    """Require authentication and one of the listed application roles."""
    def decorator(view_func):
        @login_required
        @wraps(view_func)
        def wrapped(request, *args, **kwargs):
            if request.user.is_superuser or _role(request.user) in allowed_roles:
                return view_func(request, *args, **kwargs)
            return HttpResponseForbidden(
                "Your account does not have permission to access this workspace."
            )
        return wrapped
    return decorator


def _money(value):
    return f"₦{(value or ZERO):,.2f}"


def _page_query(request):
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


def _render_list(request, *, title, description, columns, rows, queryset_count,
                 metrics=None, filters=None, page_size=50, notice="",
                 back_url="", back_label="", batch=None, action_url="", action_label=""):
    paginator = Paginator(rows, page_size)
    page_obj = paginator.get_page(request.GET.get("page"))
    context = {
        "page_title": title,
        "page_description": description,
        "columns": columns,
        "rows": page_obj.object_list,
        "total_count": queryset_count,
        "page_obj": page_obj,
        "page_query": _page_query(request),
        "metrics": metrics or [],
        "filter_options": filters or [],
        "search_query": request.GET.get("q", "").strip(),
        "notice": notice,
        "back_url": back_url,
        "back_label": back_label,
        "batch": batch,
        "action_url": action_url,
        "action_label": action_label,
        "can_approve_batch": (request.user.is_superuser or _role(request.user) == "APPROVER"),
        "can_import_batch": (request.user.is_superuser or _role(request.user) in {"ADMIN", "DATA_OFFICER"}),
    }
    return render(request, "core/workspace_list.html", context)


def _select_filter(name, label, selected, choices, first_label="All"):
    options = [{"value": "", "label": first_label}]
    options.extend({"value": str(value), "label": str(display)} for value, display in choices)
    return {"name": name, "label": label, "selected": str(selected or ""), "options": options}


@roles_required(*IMPORT_ROLES)
def import_batch_list(request):
    batches = ImportBatch.objects.select_related("uploaded_by").order_by("-created_at")
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    if query:
        batches = batches.filter(
            Q(title__icontains=query)
            | Q(source_sha256__icontains=query)
            | Q(uploaded_by__username__icontains=query)
        )
    if status in dict(ImportBatch.STATUS_CHOICES):
        batches = batches.filter(status=status)
    count = batches.count()
    rows = []
    for batch in batches:
        rows.append({
            "url": reverse("import_batch_detail", kwargs={"pk": batch.pk}),
            "cells": [
                batch.title,
                batch.get_source_type_display(),
                batch.fiscal_year.year if batch.fiscal_year_id else "—",
                batch.get_status_display(),
                batch.uploaded_by.username if batch.uploaded_by else "Not attributed",
                f"{batch.total_rows:,}",
                f"{batch.valid_rows:,}",
                f"{batch.invalid_rows:,}",
                f"{batch.imported_records:,}",
                batch.created_at.strftime("%d %b %Y %H:%M"),
            ],
        })
    metrics = [
        {"label": "Import batches", "value": f"{ImportBatch.objects.count():,}"},
        {"label": "Imported", "value": f"{ImportBatch.objects.filter(status='IMPORTED').count():,}"},
        {"label": "Awaiting processing", "value": f"{ImportBatch.objects.exclude(status__in=['IMPORTED', 'REJECTED', 'FAILED']).count():,}"},
        {"label": "Rejected / failed", "value": f"{ImportBatch.objects.filter(status__in=['REJECTED', 'FAILED']).count():,}"},
    ]
    filters = [_select_filter("status", "Batch status", status, ImportBatch.STATUS_CHOICES, "All statuses")]
    return _render_list(
        request,
        title="Data Import Batches",
        description="Upload annual budget workbooks, review validation results and monitor the controlled approval and import workflow.",
        columns=["Batch", "Source type", "Fiscal year", "Status", "Uploaded by", "Source rows", "Valid", "Invalid", "Imported records", "Created"],
        rows=rows,
        queryset_count=count,
        metrics=metrics,
        filters=filters,
        notice="Uploaded workbooks are inspected and staged first. A separate authorised approver must approve a clean batch before records can be imported.",
        action_url=reverse("budget_upload"),
        action_label="Upload new budget",
    )


@roles_required(*IMPORT_ROLES)
def import_batch_detail(request, pk):
    batch = get_object_or_404(ImportBatch.objects.select_related("uploaded_by"), pk=pk)
    staging = StagingRecord.objects.filter(batch=batch).order_by("source_sheet", "row_number")
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    sheet = request.GET.get("sheet", "").strip()
    if query:
        if query.isdigit():
            staging = staging.filter(Q(source_sheet__icontains=query) | Q(row_number=int(query)))
        else:
            staging = staging.filter(source_sheet__icontains=query)
    if status in dict(StagingRecord.STATUS_CHOICES):
        staging = staging.filter(status=status)
    if sheet:
        staging = staging.filter(source_sheet__icontains=sheet)
    count = staging.count()
    rows = []
    for item in staging:
        raw_preview = json.dumps(item.raw_data, ensure_ascii=False, default=str)
        error_text = "; ".join(str(error) for error in (item.validation_errors or []))
        rows.append({"cells": [
            item.source_sheet,
            str(item.row_number),
            item.get_status_display(),
            error_text[:220] or "—",
            raw_preview[:260] or "—",
        ]})
    metrics = [
        {"label": "Source rows", "value": f"{batch.total_rows:,}"},
        {"label": "Valid rows", "value": f"{batch.valid_rows:,}"},
        {"label": "Invalid rows", "value": f"{batch.invalid_rows:,}"},
        {"label": "Imported records", "value": f"{batch.imported_records:,}"},
    ]
    filters = [_select_filter("status", "Staging status", status, StagingRecord.STATUS_CHOICES, "All statuses")]
    context = {
        "page_title": f"Import Batch: {batch.title}",
        "page_description": "Worksheet-level staging and validation details for this source batch.",
        "columns": ["Worksheet", "Source row", "Validation status", "Validation errors", "Source data preview"],
        "rows": Paginator(rows, 50).get_page(request.GET.get("page")).object_list,
        "total_count": count,
        "page_obj": Paginator(rows, 50).get_page(request.GET.get("page")),
        "page_query": _page_query(request),
        "metrics": metrics,
        "filter_options": filters,
        "search_query": query,
        "notice": f"Batch status: {batch.get_status_display()}. Uploaded by: {batch.uploaded_by.username if batch.uploaded_by else 'Not attributed'}.",
        "back_url": reverse("import_batch_list"),
        "back_label": "Back to import batches",
        "batch": batch,
        "can_approve_batch": (request.user.is_superuser or _role(request.user) == "APPROVER"),
        "can_import_batch": (request.user.is_superuser or _role(request.user) in {"ADMIN", "DATA_OFFICER"}),
    }
    return render(request, "core/workspace_list.html", context)


@roles_required(*INTERNAL_ROLES)
def financial_record_list(request):
    records = FinancialRecord.objects.select_related(
        "fiscal_year", "mda", "economic_code", "programme", "funding_source"
    ).order_by("-fiscal_year__year", "mda__name", "economic_code__code", "pk")
    year = request.GET.get("year", "").strip()
    category = request.GET.get("category", "").strip()
    record_type = request.GET.get("record_type", "").strip()
    mda_id = request.GET.get("mda", "").strip()
    query = request.GET.get("q", "").strip()
    if year.isdigit(): records = records.filter(fiscal_year__year=int(year))
    if category in dict(FinancialRecord.CATEGORY_CHOICES): records = records.filter(record_category=category)
    if record_type in dict(FinancialRecord.RECORD_TYPES): records = records.filter(record_type=record_type)
    if mda_id.isdigit(): records = records.filter(mda_id=int(mda_id))
    if query:
        records = records.filter(
            Q(description__icontains=query)
            | Q(source_description__icontains=query)
            | Q(mda__name__icontains=query)
            | Q(mda__code__icontains=query)
            | Q(economic_code__code__icontains=query)
            | Q(economic_code__name__icontains=query)
            | Q(programme__name__icontains=query)
            | Q(funding_source__name__icontains=query)
        )
    count = records.count()
    total = records.aggregate(total=Sum("amount"))["total"] or ZERO
    rows = [{"cells": [
        str(r.fiscal_year.year),
        r.mda.name if r.mda else "Unassigned MDA",
        r.economic_code.code if r.economic_code else "—",
        r.description or r.source_description or "—",
        r.get_record_category_display(),
        r.get_record_type_display(),
        _money(r.amount),
    ]} for r in records]
    years = FiscalYear.objects.order_by("-year").values_list("year", "year")
    mdas = MDA.objects.order_by("name").values_list("pk", "name")
    filters = [
        _select_filter("year", "Fiscal year", year, years, "All years"),
        _select_filter("category", "Budget category", category, FinancialRecord.CATEGORY_CHOICES, "All categories"),
        _select_filter("record_type", "Record type", record_type, FinancialRecord.RECORD_TYPES, "All record types"),
        _select_filter("mda", "MDA", mda_id, mdas, "All MDAs"),
    ]
    return _render_list(
        request,
        title="Financial Records",
        description="Search and review budget and fiscal records, including their MDA, economic classification and recorded amount.",
        columns=["Year", "MDA", "Economic code", "Description", "Category", "Record type", "Amount"],
        rows=rows,
        queryset_count=count,
        metrics=[
            {"label": "Matching records", "value": f"{count:,}"},
            {"label": "Filtered amount", "value": _money(total)},
            {"label": "Fiscal years", "value": f"{FiscalYear.objects.count():,}"},
            {"label": "MDAs", "value": f"{MDA.objects.count():,}"},
        ],
        filters=filters,
        notice="Financial records are displayed read-only here. Source attribution fields are retained in the database; imported data should be corrected through the controlled import and approval process.",
    )


@roles_required(*INTERNAL_ROLES)
def mda_directory(request):
    year = request.GET.get("year", "").strip()
    query = request.GET.get("q", "").strip()
    approved_filter = Q(financial_records__record_type="APPROVED_BUDGET")
    if year.isdigit(): approved_filter &= Q(financial_records__fiscal_year__year=int(year))
    mdas = MDA.objects.annotate(
        budget_record_count=Count("financial_records", filter=approved_filter),
        expenditure_total=Sum("financial_records__amount", filter=approved_filter & Q(financial_records__record_category__in=EXPENDITURE_CATEGORIES)),
        receipts_total=Sum("financial_records__amount", filter=approved_filter & Q(financial_records__record_category__in=RECEIPT_CATEGORIES)),
    ).order_by("code")
    if query: mdas = mdas.filter(Q(name__icontains=query) | Q(code__icontains=query))
    count = mdas.count()
    rows = [{
        "url": reverse("mda_detail", kwargs={"mda_id": m.pk}) + (f"?year={year}" if year.isdigit() else ""),
        "cells": [m.code, m.name, "Active" if m.is_active else "Inactive", f"{m.budget_record_count:,}", _money(m.expenditure_total), _money(m.receipts_total)],
    } for m in mdas]
    return _render_list(
        request,
        title="MDA Directory",
        description="Browse ministries, departments and agencies with their approved budget coverage.",
        columns=["MDA code", "MDA name", "Status", "Budget records", "Expenditure", "Receipts"],
        rows=rows,
        queryset_count=count,
        metrics=[
            {"label": "Registered MDAs", "value": f"{MDA.objects.count():,}"},
            {"label": "Active MDAs", "value": f"{MDA.objects.filter(is_active=True).count():,}"},
            {"label": "With budget records", "value": f"{MDA.objects.annotate(n=Count('financial_records', filter=approved_filter)).filter(n__gt=0).count():,}"},
        ],
        filters=[_select_filter("year", "Fiscal year", year, FiscalYear.objects.order_by("-year").values_list("year", "year"), "All years")],
    )


@roles_required(*INTERNAL_ROLES)
def fiscal_year_list(request):
    query = request.GET.get("q", "").strip()
    years = FiscalYear.objects.annotate(
        record_count=Count("financial_records"),
        approved_count=Count("financial_records", filter=Q(financial_records__record_type="APPROVED_BUDGET")),
        personnel=Sum("financial_records__amount", filter=Q(financial_records__record_type="APPROVED_BUDGET", financial_records__record_category="PERSONNEL")),
        overhead=Sum("financial_records__amount", filter=Q(financial_records__record_type="APPROVED_BUDGET", financial_records__record_category="OVERHEAD")),
        capital=Sum("financial_records__amount", filter=Q(financial_records__record_type="APPROVED_BUDGET", financial_records__record_category="CAPITAL_EXPENDITURE")),
        revenue=Sum("financial_records__amount", filter=Q(financial_records__record_type="APPROVED_BUDGET", financial_records__record_category="REVENUE")),
        capital_receipts=Sum("financial_records__amount", filter=Q(financial_records__record_type="APPROVED_BUDGET", financial_records__record_category="CAPITAL_RECEIPTS")),
    ).order_by("-year")
    if query.isdigit(): years = years.filter(year=int(query))
    rows = []
    for y in years:
        expenditure = sum((y.personnel or ZERO, y.overhead or ZERO, y.capital or ZERO), ZERO)
        receipts = (y.revenue or ZERO) + (y.capital_receipts or ZERO)
        rows.append({"url": reverse("financial_record_list") + f"?year={y.year}", "cells": [str(y.year), str(y.record_count), str(y.approved_count), _money(expenditure), _money(receipts), y.start_date.isoformat() if y.start_date else "—", y.end_date.isoformat() if y.end_date else "—"]})
    return _render_list(
        request,
        title="Fiscal Years",
        description="Review financial years and their approved budget record coverage.",
        columns=["Fiscal year", "All records", "Approved records", "Total expenditure", "Total receipts", "Start date", "End date"],
        rows=rows,
        queryset_count=len(rows),
        metrics=[{"label": "Fiscal years", "value": f"{FiscalYear.objects.count():,}"}, {"label": "Financial records", "value": f"{FinancialRecord.objects.count():,}"}],
    )


@roles_required(*AUDIT_ROLES)
def audit_log_list(request):
    logs = AuditLog.objects.select_related("user").order_by("-created_at")
    query = request.GET.get("q", "").strip()
    action = request.GET.get("action", "").strip()
    if action in dict(AuditLog.ACTION_CHOICES): logs = logs.filter(action=action)
    if query:
        logs = logs.filter(Q(description__icontains=query) | Q(entity__icontains=query) | Q(object_id__icontains=query) | Q(user__username__icontains=query))
    count = logs.count()
    rows = [{"cells": [
        log.created_at.strftime("%d %b %Y %H:%M:%S"),
        log.user.username if log.user else "Anonymous / system",
        log.get_action_display(),
        log.entity or "—",
        log.object_id or "—",
        log.description,
        log.ip_address or "—",
    ]} for log in logs]
    return _render_list(
        request,
        title="Audit & Activity Log",
        description="Trace authentication, data operations, approvals, publication events and exports.",
        columns=["Timestamp", "User", "Action", "Entity", "Object ID", "Description", "IP address"],
        rows=rows,
        queryset_count=count,
        metrics=[{"label": "Matching events", "value": f"{count:,}"}, {"label": "All audit events", "value": f"{AuditLog.objects.count():,}"}],
        filters=[_select_filter("action", "Action", action, AuditLog.ACTION_CHOICES, "All actions")],
        notice="Audit logs are read-only. Event attribution reflects the user recorded when the event occurred; historical unattributed events are not retroactively assigned.",
    )


@roles_required(*ADMIN_ROLES)
def user_management(request):
    users = User.objects.order_by("username")
    query = request.GET.get("q", "").strip()
    active = request.GET.get("active", "").strip()
    if query:
        users = users.filter(Q(username__icontains=query) | Q(first_name__icontains=query) | Q(last_name__icontains=query) | Q(email__icontains=query))
    if active == "yes": users = users.filter(is_active=True)
    elif active == "no": users = users.filter(is_active=False)
    count = users.count()
    rows = []
    for user in users:
        try:
            profile = user.profile
            role_name = profile.get_role_display()
            department = profile.department or "—"
        except UserProfile.DoesNotExist:
            role_name = "No application role"
            department = "—"
        rows.append({"cells": [
            user.username,
            (user.get_full_name() or "—"),
            user.email or "—",
            role_name,
            department,
            "Active" if user.is_active else "Inactive",
            "Yes" if user.is_staff else "No",
            user.last_login.strftime("%d %b %Y %H:%M") if user.last_login else "Never",
        ]})
    return _render_list(
        request,
        title="User & Role Management",
        description="Review registered accounts, application roles and account status.",
        columns=["Username", "Full name", "Email", "Application role", "Department", "Status", "Staff access", "Last login"],
        rows=rows,
        queryset_count=count,
        metrics=[{"label": "Registered users", "value": f"{User.objects.count():,}"}, {"label": "Active users", "value": f"{User.objects.filter(is_active=True).count():,}"}, {"label": "Staff accounts", "value": f"{User.objects.filter(is_staff=True).count():,}"}],
        filters=[_select_filter("active", "Account status", active, [("yes", "Active"), ("no", "Inactive")], "All accounts")],
        notice="This is the application's user and role overview. Account creation, password resets and privilege changes remain in the protected Django system administration interface.",
        back_url="/admin/auth/user/",
        back_label="Open account administration",
    )



class FiscalYearForm(forms.ModelForm):
    class Meta:
        model = FiscalYear
        fields = ["year", "start_date", "end_date"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }

    def clean(self):
        cleaned_data = super().clean()
        year = cleaned_data.get("year")
        start = cleaned_data.get("start_date")
        end = cleaned_data.get("end_date")

        if start and end and end < start:
            raise forms.ValidationError(
                "End date cannot be earlier than start date."
            )

        if year and start and start.year != year:
            self.add_error(
                "start_date",
                "Start date must fall within the selected fiscal year."
            )

        if year and end and end.year != year:
            self.add_error(
                "end_date",
                "End date must fall within the selected fiscal year."
            )

        return cleaned_data


@roles_required(*ADMIN_ROLES)
def fiscal_year_create(request):
    if request.method == "POST":
        form = FiscalYearForm(request.POST)

        if form.is_valid():
            fiscal_year = form.save()
            messages.success(
                request,
                f"Fiscal Year {fiscal_year.year} created successfully."
            )
            return redirect("fiscal_year_list")
    else:
        form = FiscalYearForm()

    return render(
        request,
        "core/fiscal_year_form.html",
        {"form": form},
    )
