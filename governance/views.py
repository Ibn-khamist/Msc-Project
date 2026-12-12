
import hashlib
import json
import csv
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.http import FileResponse, HttpResponse, HttpResponseForbidden
from django.core.paginator import Paginator
from django.views.decorators.http import require_GET
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import UserProfile
from budget.models import FiscalYear, FinancialRecord
from .models import AuditLog, Publication, PublicationDocument
from .forms import PublicationDocumentForm


ACTIVE_PUBLICATION_STATUSES = [
    "DRAFT",
    "SUBMITTED",
    "APPROVED",
    "PUBLISHED",
]

INTERNAL_ROLES = {"ADMIN", "DATA_OFFICER", "APPROVER"}


def user_has_role(user, *roles):
    """Check a user's role. Superusers have all workflow permissions."""
    if user.is_superuser:
        return True

    try:
        return user.profile.role in roles
    except UserProfile.DoesNotExist:
        return False


def internal_navigation_permissions(user):
    """Return navigation flags for an already-authorised internal user."""
    role = None
    if user.is_superuser:
        role = "ADMIN"
    else:
        try:
            role = user.profile.role
        except UserProfile.DoesNotExist:
            pass

    return {
        "can_access_admin": bool(user.is_staff),
        "can_view_reports": bool(
            user.is_superuser or role in {"ADMIN", "ANALYST", "APPROVER"}
        ),
    }


def calculate_dataset_snapshot(fiscal_year):
    """
    Calculate a reproducible SHA-256 fingerprint, record count,
    and financial total for the approved budget of one fiscal year.
    """

    records = FinancialRecord.objects.filter(
        fiscal_year=fiscal_year,
        record_type="APPROVED_BUDGET",
    ).order_by("id")

    digest = hashlib.sha256()

    fields = [
        "id",
        "record_type",
        "record_category",
        "mda_id",
        "economic_code_id",
        "programme_id",
        "funding_source_id",
        "source_description",
        "amount",
        "description",
        "source_file",
        "source_sheet",
        "source_row",
        "fingerprint",
    ]

    record_count = 0

    for row in records.values_list(*fields).iterator(chunk_size=1000):
        row_data = json.dumps(
            row,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )

        digest.update(row_data.encode("utf-8"))
        digest.update(b"\n")
        record_count += 1

    total_amount = (
        records.aggregate(total=Sum("amount"))["total"]
        or Decimal("0.00")
    )

    return {
        "record_count": record_count,
        "total_amount": total_amount,
        "dataset_sha256": digest.hexdigest(),
    }


def snapshot_matches(publication):
    """Check whether the fiscal-year dataset still matches its snapshot."""

    current = calculate_dataset_snapshot(publication.fiscal_year)

    return (
        current["record_count"] == publication.record_count
        and current["total_amount"] == publication.total_amount
        and current["dataset_sha256"] == publication.dataset_sha256
    ), current


def record_publication_activity(request, publication, action, description):
    """Write a publication workflow event to the existing audit log."""

    AuditLog.objects.create(
        user=request.user,
        action=action,
        entity="Publication",
        object_id=str(publication.pk),
        description=description,
        ip_address=request.META.get("REMOTE_ADDR"),
        metadata={
            "publication_id": publication.pk,
            "fiscal_year": publication.fiscal_year.year,
            "status": publication.status,
            "record_count": publication.record_count,
            "total_amount": str(publication.total_amount),
            "dataset_sha256": publication.dataset_sha256,
        },
    )


def return_publication_to_draft(publication, current_snapshot):
    """
    Invalidate an earlier submission or approval if the underlying
    budget dataset has changed.
    """

    publication.status = "DRAFT"
    publication.submitted_by = None
    publication.submitted_at = None
    publication.approved_by = None
    publication.approved_at = None

    publication.record_count = current_snapshot["record_count"]
    publication.total_amount = current_snapshot["total_amount"]
    publication.dataset_sha256 = current_snapshot["dataset_sha256"]

    publication.save(
        update_fields=[
            "status",
            "submitted_by",
            "submitted_at",
            "approved_by",
            "approved_at",
            "record_count",
            "total_amount",
            "dataset_sha256",
            "updated_at",
        ]
    )


@login_required
def publication_list(request):
    """Display publication records to authorised internal users."""

    if not user_has_role(request.user, *INTERNAL_ROLES):
        return HttpResponseForbidden(
            "You do not have permission to access publication management."
        )

    publications = Publication.objects.select_related(
        "fiscal_year",
        "created_by",
        "submitted_by",
        "approved_by",
        "published_by",
    ).order_by("-created_at")

    return render(
        request,
        "governance/publication_list.html",
        {
            "publications": publications,
            **internal_navigation_permissions(request.user),
        },
    )


@login_required
def publication_create(request):
    """Create a draft publication for an existing approved budget year."""

    if not user_has_role(request.user, "ADMIN", "DATA_OFFICER"):
        return HttpResponseForbidden(
            "You do not have permission to prepare publications."
        )

    available_years = FiscalYear.objects.filter(
        financial_records__record_type="APPROVED_BUDGET"
    ).distinct().order_by("-year")

    if request.method == "POST":
        fiscal_year_id = request.POST.get("fiscal_year", "").strip()
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()

        fiscal_year = FiscalYear.objects.filter(
            pk=fiscal_year_id
        ).first()

        if not fiscal_year:
            messages.error(request, "Select a valid fiscal year.")

        elif not title:
            messages.error(request, "Publication title is required.")

        elif Publication.objects.filter(
            fiscal_year=fiscal_year,
            status__in=ACTIVE_PUBLICATION_STATUSES,
        ).exists():
            messages.error(
                request,
                "This fiscal year already has an active publication."
            )

        else:
            snapshot = calculate_dataset_snapshot(fiscal_year)

            if snapshot["record_count"] == 0:
                messages.error(
                    request,
                    "This fiscal year has no approved budget records."
                )
            else:
                try:
                    with transaction.atomic():
                        publication = Publication.objects.create(
                            fiscal_year=fiscal_year,
                            title=title,
                            description=description,
                            status="DRAFT",
                            created_by=request.user,
                            record_count=snapshot["record_count"],
                            total_amount=snapshot["total_amount"],
                            dataset_sha256=snapshot["dataset_sha256"],
                        )

                        record_publication_activity(
                            request,
                            publication,
                            "CREATE",
                            (
                                f"Created draft publication "
                                f"'{publication.title}' for FY "
                                f"{fiscal_year.year}."
                            ),
                        )

                    messages.success(
                        request,
                        "Draft publication created successfully."
                    )
                    return redirect("publication_detail", pk=publication.pk)

                except IntegrityError:
                    messages.error(
                        request,
                        "An active publication already exists for this fiscal year."
                    )

    return render(
        request,
        "governance/publication_create.html",
        {
            "fiscal_years": available_years,
            **internal_navigation_permissions(request.user),
        },
    )


@login_required
def publication_detail(request, pk):
    """Display the status, approval history and dataset details."""

    if not user_has_role(request.user, *INTERNAL_ROLES):
        return HttpResponseForbidden(
            "You do not have permission to view this publication."
        )

    publication = get_object_or_404(
        Publication.objects.select_related(
            "fiscal_year",
            "created_by",
            "submitted_by",
            "approved_by",
            "published_by",
        ),
        pk=pk,
    )

    can_submit = (
        user_has_role(request.user, "ADMIN", "DATA_OFFICER")
        and (
            publication.created_by_id == request.user.id
            or user_has_role(request.user, "ADMIN")
        )
    )

    can_review = (
        user_has_role(request.user, "APPROVER")
        and publication.submitted_by_id != request.user.id
    )

    can_publish = (
        user_has_role(request.user, "APPROVER")
        and publication.status == "APPROVED"
    )

    can_withdraw = (
        user_has_role(request.user, "ADMIN", "APPROVER")
        and publication.status == "PUBLISHED"
    )

    return render(
        request,
        "governance/publication_detail.html",
        {
            "publication": publication,
            "can_submit": can_submit,
            "can_review": can_review,
            "can_publish": can_publish,
            "can_withdraw": can_withdraw,
            "can_upload_pdf": user_has_role(request.user, "ADMIN", "DATA_OFFICER"),
            "publication_documents": publication.documents.select_related("uploaded_by").all(),
            "publication_document_form": PublicationDocumentForm(),
            "can_publish_documents": user_has_role(request.user, "ADMIN"),
            **internal_navigation_permissions(request.user),
        },
    )


@login_required
@require_POST
def publication_document_upload(request, pk):
    if not user_has_role(request.user, "ADMIN", "DATA_OFFICER"):
        return HttpResponseForbidden("Only administrators and data officers can upload publication documents.")
    publication = get_object_or_404(Publication, pk=pk)
    form = PublicationDocumentForm(request.POST, request.FILES)
    if not form.is_valid():
        for field_errors in form.errors.values():
            for error in field_errors:
                messages.error(request, error)
        return redirect("publication_detail", pk=pk)
    document = form.save(commit=False)
    document.publication = publication
    document.uploaded_by = request.user
    if not user_has_role(request.user, "ADMIN"):
        document.is_public = False
    uploaded = request.FILES.get("file")
    if not uploaded or uploaded.size > 60 * 1024 * 1024:
        messages.error(request, "Choose a PDF document no larger than 60 MB.")
        return redirect("publication_detail", pk=pk)
    header = uploaded.read(5)
    uploaded.seek(0)
    if header != b"%PDF-":
        messages.error(request, "The selected file does not appear to be a valid PDF document.")
        return redirect("publication_detail", pk=pk)
    document.full_clean()
    document.save()
    record_publication_activity(
        request, publication, "UPDATE",
        f"Uploaded publication document '{document.title}' for FY{publication.fiscal_year.year}.",
    )
    messages.success(request, "Budget publication PDF uploaded successfully.")
    return redirect("publication_detail", pk=pk)


@login_required
@require_POST
def publication_document_visibility(request, pk, document_id):
    if not user_has_role(request.user, "ADMIN"):
        return HttpResponseForbidden("Only a system administrator can change public document visibility.")
    publication = get_object_or_404(Publication, pk=pk)
    document = get_object_or_404(PublicationDocument, pk=document_id, publication=publication)
    new_visibility = not document.is_public
    if new_visibility and publication.status != "PUBLISHED":
        messages.error(request, "A document cannot be made public until its parent budget publication has been published.")
        return redirect("publication_detail", pk=pk)
    document.is_public = new_visibility
    document.save(update_fields=["is_public"])
    record_publication_activity(
        request, publication, "UPDATE",
        f"Changed public visibility for publication document '{document.title}' to {document.is_public}.",
    )
    messages.success(request, "Document visibility updated.")
    return redirect("publication_detail", pk=pk)


@login_required
@require_POST
def publication_submit(request, pk):
    """Submit a draft to an independent approver."""

    if not user_has_role(request.user, "ADMIN", "DATA_OFFICER"):
        return HttpResponseForbidden(
            "You do not have permission to submit publications."
        )

    with transaction.atomic():
        publication = get_object_or_404(
            Publication.objects.select_for_update(),
            pk=pk,
        )

        if (
            publication.created_by_id != request.user.id
            and not user_has_role(request.user, "ADMIN")
        ):
            return HttpResponseForbidden(
                "You can only submit a publication you created."
            )

        if publication.status != "DRAFT":
            messages.error(request, "Only draft publications can be submitted.")
            return redirect("publication_detail", pk=pk)

        snapshot = calculate_dataset_snapshot(publication.fiscal_year)

        if snapshot["record_count"] == 0:
            messages.error(
                request,
                "There are no approved budget records to submit."
            )
            return redirect("publication_detail", pk=pk)

        publication.status = "SUBMITTED"
        publication.submitted_by = request.user
        publication.submitted_at = timezone.now()
        publication.record_count = snapshot["record_count"]
        publication.total_amount = snapshot["total_amount"]
        publication.dataset_sha256 = snapshot["dataset_sha256"]

        publication.save(
            update_fields=[
                "status",
                "submitted_by",
                "submitted_at",
                "record_count",
                "total_amount",
                "dataset_sha256",
                "updated_at",
            ]
        )

        record_publication_activity(
            request,
            publication,
            "SUBMIT",
            (
                f"Submitted publication '{publication.title}' "
                f"for FY {publication.fiscal_year.year} approval."
            ),
        )

    messages.success(request, "Publication submitted for independent approval.")
    return redirect("publication_detail", pk=pk)


@login_required
@require_POST
def publication_approve(request, pk):
    """Approve a submitted publication, but never approve your own submission."""

    if not user_has_role(request.user, "APPROVER"):
        return HttpResponseForbidden(
            "Only authorised approvers can approve publications."
        )

    with transaction.atomic():
        publication = get_object_or_404(
            Publication.objects.select_for_update(),
            pk=pk,
        )

        if publication.status != "SUBMITTED":
            messages.error(
                request,
                "Only submitted publications can be approved."
            )
            return redirect("publication_detail", pk=pk)

        if publication.submitted_by_id == request.user.id:
            return HttpResponseForbidden(
                "You cannot approve a publication you submitted."
            )

        matches, current_snapshot = snapshot_matches(publication)

        if not matches:
            return_publication_to_draft(publication, current_snapshot)

            record_publication_activity(
                request,
                publication,
                "UPDATE",
                (
                    f"Returned publication '{publication.title}' "
                    "to draft because its dataset changed after submission."
                ),
            )

            messages.error(
                request,
                "The budget dataset changed after submission. "
                "The publication has returned to Draft and must be submitted again."
            )
            return redirect("publication_detail", pk=pk)

        publication.status = "APPROVED"
        publication.approved_by = request.user
        publication.approved_at = timezone.now()
        publication.save(
            update_fields=[
                "status",
                "approved_by",
                "approved_at",
                "updated_at",
            ]
        )

        record_publication_activity(
            request,
            publication,
            "APPROVE",
            (
                f"Approved publication '{publication.title}' "
                f"for FY {publication.fiscal_year.year}."
            ),
        )

    messages.success(
        request,
        "Publication approved. It is not public until it is published."
    )
    return redirect("publication_detail", pk=pk)


@login_required
@require_POST
def publication_reject(request, pk):
    """Reject a submitted publication with a mandatory reason."""

    if not user_has_role(request.user, "APPROVER"):
        return HttpResponseForbidden(
            "Only authorised approvers can reject publications."
        )

    reason = request.POST.get("rejection_reason", "").strip()

    if not reason:
        messages.error(request, "A rejection reason is required.")
        return redirect("publication_detail", pk=pk)

    with transaction.atomic():
        publication = get_object_or_404(
            Publication.objects.select_for_update(),
            pk=pk,
        )

        if publication.status != "SUBMITTED":
            messages.error(
                request,
                "Only submitted publications can be rejected."
            )
            return redirect("publication_detail", pk=pk)

        if publication.submitted_by_id == request.user.id:
            return HttpResponseForbidden(
                "You cannot reject a publication you submitted."
            )

        publication.status = "REJECTED"
        publication.rejection_reason = reason
        publication.save(
            update_fields=[
                "status",
                "rejection_reason",
                "updated_at",
            ]
        )

        record_publication_activity(
            request,
            publication,
            "REJECT",
            (
                f"Rejected publication '{publication.title}' "
                f"for FY {publication.fiscal_year.year}. "
                f"Reason: {reason}"
            ),
        )

    messages.success(request, "Publication rejected.")
    return redirect("publication_detail", pk=pk)


@login_required
@require_POST
def publication_publish(request, pk):
    """Make an independently approved, unchanged dataset public."""

    if not user_has_role(request.user, "APPROVER"):
        return HttpResponseForbidden(
            "Only authorised approvers can publish datasets."
        )

    with transaction.atomic():
        publication = get_object_or_404(
            Publication.objects.select_for_update(),
            pk=pk,
        )

        if publication.status != "APPROVED":
            messages.error(
                request,
                "Only approved publications can be published."
            )
            return redirect("publication_detail", pk=pk)

        matches, current_snapshot = snapshot_matches(publication)

        if not matches:
            return_publication_to_draft(publication, current_snapshot)

            record_publication_activity(
                request,
                publication,
                "UPDATE",
                (
                    f"Approval invalidated for '{publication.title}' "
                    "because the dataset changed before publication."
                ),
            )

            messages.error(
                request,
                "The dataset changed after approval. "
                "The publication has returned to Draft and must go through approval again."
            )
            return redirect("publication_detail", pk=pk)

        publication.status = "PUBLISHED"
        publication.published_by = request.user
        publication.published_at = timezone.now()
        publication.save(
            update_fields=[
                "status",
                "published_by",
                "published_at",
                "updated_at",
            ]
        )

        record_publication_activity(
            request,
            publication,
            "PUBLISH",
            (
                f"Published '{publication.title}' "
                f"for FY {publication.fiscal_year.year}."
            ),
        )

    messages.success(request, "The approved dataset has been published.")
    return redirect("publication_detail", pk=pk)


@login_required
@require_POST
def publication_withdraw(request, pk):
    """Withdraw a published dataset from public access."""

    if not user_has_role(request.user, "APPROVER", "ADMIN"):
        return HttpResponseForbidden(
            "You do not have permission to withdraw publications."
        )

    with transaction.atomic():
        publication = get_object_or_404(
            Publication.objects.select_for_update(),
            pk=pk,
        )

        if publication.status != "PUBLISHED":
            messages.error(
                request,
                "Only published datasets can be withdrawn."
            )
            return redirect("publication_detail", pk=pk)

        publication.status = "WITHDRAWN"
        publication.save(
            update_fields=["status", "updated_at"]
        )

        record_publication_activity(
            request,
            publication,
            "WITHDRAW",
            (
                f"Withdrew publication '{publication.title}' "
                f"for FY {publication.fiscal_year.year}."
            ),
        )

    messages.success(request, "Publication withdrawn from public access.")
    return redirect("publication_detail", pk=pk)

def get_verified_publication(pk):
    """
    Return a published dataset only if its current budget records
    still match the approved publication snapshot.
    """
    publication = get_object_or_404(
        Publication.objects.select_related("fiscal_year"),
        pk=pk,
        status="PUBLISHED",
    )

    matches, current_snapshot = snapshot_matches(publication)

    if not matches:
        return None

    return publication


def safe_public_text(value):
    """Prevent spreadsheet formula injection in public CSV downloads."""
    if value is None:
        return ""

    value = str(value)

    if value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value

    return value


@require_GET
def public_publication_list(request):
    """
    Display only published datasets whose current financial
    records still match their approved integrity snapshots.
    """

    published_publications = Publication.objects.filter(
        status="PUBLISHED"
    ).select_related(
        "fiscal_year",
        "published_by",
    ).order_by(
        "-fiscal_year__year",
        "-published_at",
    )

    verified_publications = []

    for publication in published_publications:
        matches, current_snapshot = snapshot_matches(publication)

        if matches:
            verified_publications.append(publication)

    # PUBLIC_PDF_CATALOG_CONTEXT: registered official MTEF and budget PDFs.
    from mtef.public_pdf_catalog import get_public_pdf_catalog

    context = {"publications": verified_publications}
    context.update(get_public_pdf_catalog())
    return render(
        request,
        "governance/public_publication_list.html",
        context,
    )


@require_GET
def public_publication_detail(request, pk):
    """Display budget records belonging to one verified publication."""

    publication = get_verified_publication(pk)

    if publication is None:
        return HttpResponse(
            "This dataset is temporarily unavailable because its integrity "
            "verification failed. Contact the responsible budget authority.",
            status=409,
        )

    records = FinancialRecord.objects.filter(
        fiscal_year=publication.fiscal_year,
        record_type="APPROVED_BUDGET",
    ).select_related(
        "mda",
        "economic_code",
        "programme",
        "funding_source",
    ).order_by(
        "mda__name",
        "economic_code__code",
        "id",
    )

    paginator = Paginator(records, 50)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = {
        "publication": publication,
        "page_obj": page_obj,
    }

    return render(
        request,
        "governance/public_publication_detail.html",
        context,
    )


@require_GET
def public_publication_document_view(request, pk, document_id):
    publication = get_verified_publication(pk)
    if publication is None:
        return HttpResponse("This publication is not available.", status=409)
    document = get_object_or_404(PublicationDocument, pk=document_id, publication=publication, is_public=True)
    AuditLog.objects.create(user=request.user if request.user.is_authenticated else None, action="EXPORT", entity="PublicationDocument", object_id=str(document.pk), description=f"Viewed public PDF '{document.title}'.", ip_address=request.META.get("REMOTE_ADDR"), metadata={"publication_id": publication.pk, "document_id": document.pk, "public_download": True, "export_format": "PDF_VIEW"})
    return FileResponse(document.file.open("rb"), as_attachment=False, filename=document.file.name.rsplit("/", 1)[-1], content_type="application/pdf")


@require_GET
def public_publication_document_download(request, pk, document_id):
    publication = get_verified_publication(pk)
    if publication is None:
        return HttpResponse("This publication is not available.", status=409)
    document = get_object_or_404(PublicationDocument, pk=document_id, publication=publication, is_public=True)
    AuditLog.objects.create(user=request.user if request.user.is_authenticated else None, action="EXPORT", entity="PublicationDocument", object_id=str(document.pk), description=f"Downloaded public PDF '{document.title}'.", ip_address=request.META.get("REMOTE_ADDR"), metadata={"publication_id": publication.pk, "document_id": document.pk, "public_download": True, "export_format": "PDF"})
    return FileResponse(document.file.open("rb"), as_attachment=True, filename=document.file.name.rsplit("/", 1)[-1], content_type="application/pdf")


@require_GET
def public_publication_download(request, pk):
    """Download the complete dataset for a verified published budget."""

    publication = get_verified_publication(pk)

    if publication is None:
        return HttpResponse(
            "Dataset integrity verification failed. Download unavailable.",
            status=409,
        )

    records = FinancialRecord.objects.filter(
        fiscal_year=publication.fiscal_year,
        record_type="APPROVED_BUDGET",
    ).select_related(
        "mda",
        "economic_code",
        "programme",
        "funding_source",
    ).order_by(
        "mda__name",
        "economic_code__code",
        "id",
    )

    response = HttpResponse(
        content_type="text/csv; charset=utf-8"
    )

    response["Content-Disposition"] = (
        f'attachment; filename="zamfara_public_budget_'
        f'{publication.fiscal_year.year}.csv"'
    )

    response.write("\ufeff")

    writer = csv.writer(response)

    writer.writerow([
        "Fiscal Year",
        "MDA Code",
        "MDA Name",
        "Economic Code",
        "Economic Description",
        "Budget Category",
        "Programme Code",
        "Programme Name",
        "Funding Source Code",
        "Funding Source Name",
        "Source Description",
        "Amount (NGN)",
        "Description",
    ])

    for record in records.iterator(chunk_size=1000):
        writer.writerow([
            publication.fiscal_year.year,
            safe_public_text(record.mda.code if record.mda else ""),
            safe_public_text(record.mda.name if record.mda else ""),
            safe_public_text(
                record.economic_code.code if record.economic_code else ""
            ),
            safe_public_text(
                record.economic_code.name if record.economic_code else ""
            ),
            safe_public_text(record.get_record_category_display()),
            safe_public_text(
                record.programme.code if record.programme else ""
            ),
            safe_public_text(
                record.programme.name if record.programme else ""
            ),
            safe_public_text(
                record.funding_source.code if record.funding_source else ""
            ),
            safe_public_text(
                record.funding_source.name if record.funding_source else ""
            ),
            safe_public_text(record.source_description),
            format(record.amount, "f"),
            safe_public_text(record.description),
        ])

    # Record public downloads, including anonymous downloads.
    AuditLog.objects.create(
        user=(
            request.user
            if request.user.is_authenticated
            else None
        ),
        action="EXPORT",
        entity="Publication",
        object_id=str(publication.pk),
        description=(
            f"Downloaded public FY {publication.fiscal_year.year} "
            f"budget dataset as CSV."
        ),
        ip_address=request.META.get("REMOTE_ADDR"),
        metadata={
            "publication_id": publication.pk,
            "fiscal_year": publication.fiscal_year.year,
            "record_count": publication.record_count,
            "total_amount": str(publication.total_amount),
            "export_format": "CSV",
            "public_download": True,
        },
    )

    return response
