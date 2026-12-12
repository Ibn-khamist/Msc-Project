"""Browser-based budget upload, review, approval and import actions."""

import hashlib
import os
import tempfile
from io import StringIO
from pathlib import Path

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.management import call_command
from django.core.management.base import CommandError
from django.http import FileResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import get_valid_filename

from accounts.models import UserProfile
from imports.models import ImportBatch


MAX_UPLOAD_BYTES = 50 * 1024 * 1024
UPLOAD_ROLES = {"ADMIN", "DATA_OFFICER"}


def _role(user):
    if user.is_superuser:
        return "ADMIN"
    try:
        return user.profile.role
    except UserProfile.DoesNotExist:
        return None


def _allowed(user, roles):
    return user.is_superuser or _role(user) in roles


@login_required
def budget_upload(request):
    if not _allowed(request.user, UPLOAD_ROLES):
        return HttpResponseForbidden("Only administrators and data officers can upload budget workbooks.")

    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        year_text = request.POST.get("fiscal_year", "").strip()
        uploaded_file = request.FILES.get("budget_file")
        errors = []

        if not title:
            errors.append("Enter a descriptive title for this budget.")
        if not year_text.isdigit() or not (2026 <= int(year_text) <= 9999):
            errors.append("This upload workflow currently supports FY2026 and later years using the approved workbook template.")
        if not uploaded_file:
            errors.append("Choose an Excel budget workbook to upload.")
        elif Path(uploaded_file.name).suffix.lower() != ".xlsx":
            errors.append("The annual budget importer accepts .xlsx Excel workbooks only.")
        elif uploaded_file.size > MAX_UPLOAD_BYTES:
            errors.append("The selected workbook exceeds the 50 MB upload limit.")

        if errors:
            for error in errors:
                messages.error(request, error)
        else:
            temp_path = None
            try:
                safe_name = get_valid_filename(Path(uploaded_file.name).name)
                temp_dir = tempfile.mkdtemp(prefix="mtef_budget_upload_")
                temp_path = os.path.join(temp_dir, safe_name)
                digest = hashlib.sha256()
                with open(temp_path, "wb") as temp_file:
                    for chunk in uploaded_file.chunks():
                        temp_file.write(chunk)
                        digest.update(chunk)
                source_hash = digest.hexdigest()

                output = StringIO()
                call_command(
                    "stage_2026_budget",
                    file=temp_path,
                    fiscal_year=int(year_text),
                    title=title,
                    apply=True,
                    actor=request.user.username,
                    stdout=output,
                    stderr=output,
                )
                batch = ImportBatch.objects.filter(
                    source_sha256=source_hash,
                ).first()
                if batch is None:
                    raise CommandError("The workbook was processed, but its import batch could not be located. Contact the system administrator.")
                messages.success(request, "Workbook uploaded and staged. Review the validation results before requesting approval.")
                return redirect("import_batch_detail", pk=batch.pk)
            except CommandError as exc:
                messages.error(request, str(exc))
            except Exception as exc:
                messages.error(request, f"Upload could not be completed: {exc}")
            finally:
                if temp_path and os.path.exists(temp_path):
                    os.remove(temp_path)
                if "temp_dir" in locals() and os.path.isdir(temp_dir):
                    os.rmdir(temp_dir)

    return render(request, "imports/budget_upload.html", {
        "page_title": "Upload New Budget",
        "max_upload_mb": MAX_UPLOAD_BYTES // (1024 * 1024),
    })


@login_required
def approve_budget_batch(request, pk):
    if request.method != "POST":
        return redirect("import_batch_detail", pk=pk)
    if not _allowed(request.user, {"APPROVER"}):
        return HttpResponseForbidden("Only an authorised approver can approve budget imports.")

    batch = get_object_or_404(ImportBatch, pk=pk)
    if batch.uploaded_by_id == request.user.id:
        messages.error(request, "The uploader cannot approve their own batch. A different authorised approver must review it.")
        return redirect("import_batch_detail", pk=pk)

    try:
        call_command(
            "approve_2026_budget",
            batch_id=batch.pk,
            actor=request.user.username,
            stdout=StringIO(),
            stderr=StringIO(),
        )
        messages.success(request, "Budget batch approved. It is now ready for import.")
    except CommandError as exc:
        messages.error(request, str(exc))
    return redirect("import_batch_detail", pk=pk)


@login_required
def import_approved_budget_batch(request, pk):
    if request.method != "POST":
        return redirect("import_batch_detail", pk=pk)
    if not _allowed(request.user, UPLOAD_ROLES):
        return HttpResponseForbidden("Only administrators and data officers can import approved budget batches.")

    batch = get_object_or_404(ImportBatch, pk=pk)
    try:
        call_command(
            "import_2026_budget",
            batch_id=batch.pk,
            apply=True,
            actor=request.user.username,
            stdout=StringIO(),
            stderr=StringIO(),
        )
        messages.success(request, "Approved budget records were imported successfully and are now available to the dashboard and reports.")
    except CommandError as exc:
        messages.error(request, str(exc))
    except Exception as exc:
        messages.error(request, f"Import was stopped: {exc}")
    return redirect("import_batch_detail", pk=pk)


@login_required
def download_import_source(request, pk):
    if not _allowed(request.user, {"ADMIN", "DATA_OFFICER", "APPROVER"}):
        return HttpResponseForbidden("You do not have permission to download source import files.")
    batch = get_object_or_404(ImportBatch, pk=pk)
    if not batch.file or not batch.file.storage.exists(batch.file.name):
        return HttpResponseForbidden("The source workbook is unavailable.")
    return FileResponse(
        batch.file.open("rb"), as_attachment=True,
        filename=Path(batch.file.name).name,
    )
