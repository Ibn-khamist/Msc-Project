"""Public PDF catalog for official MTEF and budget source documents.

Only PDF files attached to registered MTEF framework document records or
registered annual budget publication document records are exposed here.
Draft framework/publication status is shown as metadata; this module never
changes approval or visibility flags.
"""
from pathlib import PurePosixPath

from django.apps import apps
from django.db import models
from django.http import FileResponse, Http404
from django.urls import reverse
from django.views.decorators.http import require_GET


PUBLIC_MTEF_PERIODS = {(2025, 2027), (2026, 2028), (2027, 2029)}
PUBLIC_BUDGET_YEARS = {2025, 2026}


def _model_label(model):
    return getattr(getattr(model, "_meta", None), "label_lower", "")


def _visibility_allows_public(obj):
    """Respect explicit document visibility controls; absent flags default to source-archive policy."""
    meta = obj._meta
    explicit = False
    for name in ("is_public", "public", "publicly_available"):
        try:
            field = meta.get_field(name)
        except Exception:
            continue
        if isinstance(field, models.BooleanField):
            explicit = True
            if not bool(getattr(obj, name, False)):
                return False
    for name in ("visibility", "access_level"):
        try:
            field = meta.get_field(name)
        except Exception:
            continue
        if getattr(field, "choices", None):
            explicit = True
            value = str(getattr(obj, name, "")).strip().upper()
            if value not in {"PUBLIC", "PUBLISHED", "PUBLICLY_AVAILABLE"}:
                return False
    return True if explicit else True


def _related_fields(model, parent_label):
    matches = []
    for field in model._meta.fields:
        if not getattr(field, "is_relation", False) or not getattr(field, "many_to_one", False):
            continue
        remote = getattr(getattr(field, "remote_field", None), "model", None)
        if remote is not None and _model_label(remote) == parent_label:
            matches.append(field.name)
    return matches


def _pdf_file_fields(model, obj):
    for field in model._meta.fields:
        if not isinstance(field, models.FileField):
            continue
        value = getattr(obj, field.name, None)
        if not value or not getattr(value, "name", ""):
            continue
        filename = PurePosixPath(str(value.name)).name
        if PurePosixPath(filename).suffix.lower() != ".pdf":
            continue
        try:
            url = value.url
        except Exception:
            continue
        if url:
            yield field.name, value, filename, url


def _title_for(obj, fallback):
    for name in ("title", "document_title", "name", "label", "description"):
        value = getattr(obj, name, None)
        if value:
            return str(value)
    return fallback


def _document_type_for(obj):
    getter = getattr(obj, "get_document_type_display", None)
    if callable(getter):
        try:
            return str(getter() or "Official PDF")
        except Exception:
            pass
    for name in ("document_type", "doc_type", "category"):
        value = getattr(obj, name, None)
        if value:
            return str(value)
    return "Official PDF"


def _base_item(kind, model, obj, file_field, filename, url, period, parent_status, notice):
    return {
        "kind": kind,
        "object_id": obj.pk,
        "file_field": file_field,
        "title": _title_for(obj, filename),
        "filename": filename,
        "document_type": _document_type_for(obj),
        "period": period,
        "parent_status": parent_status,
        "notice": notice,
        "url": url,
        "download_url": reverse("mtef:public_pdf_download", kwargs={
            "source_type": kind,
            "object_id": obj.pk,
            "file_field_name": file_field,
        }),
    }


def _public_framework_pdfs():
    output = []
    try:
        app_config = apps.get_app_config("mtef")
        framework_model = apps.get_model("mtef", "MTEFFramework")
    except (LookupError, KeyError):
        return output

    framework_label = _model_label(framework_model)
    for model in app_config.get_models():
        file_fields = [f for f in model._meta.fields if isinstance(f, models.FileField)]
        relation_fields = _related_fields(model, framework_label)
        if not file_fields or not relation_fields:
            continue
        try:
            queryset = model.objects.select_related(*relation_fields).all()
            for obj in queryset:
                if not _visibility_allows_public(obj):
                    continue
                parent = next((getattr(obj, name, None) for name in relation_fields if getattr(obj, name, None)), None)
                if parent is None:
                    continue
                period_tuple = (getattr(parent, "start_year", None), getattr(parent, "end_year", None))
                if period_tuple not in PUBLIC_MTEF_PERIODS:
                    continue
                status_getter = getattr(parent, "get_status_display", None)
                status = status_getter() if callable(status_getter) else getattr(parent, "status", "Draft")
                period = f"{period_tuple[0]}–{period_tuple[1]}"
                notice = (
                    f"Public source PDF for the {period} planning period. "
                    f"Framework status: {status}. This document does not itself certify MTEF approval."
                )
                for field_name, _file_value, filename, url in _pdf_file_fields(model, obj):
                    output.append(_base_item("mtef", model, obj, field_name, filename, url, period, status, notice))
        except Exception:
            # One incompatible optional document model must not take down the public budget portal.
            continue
    return output


def _public_budget_pdfs():
    output = []
    try:
        app_config = apps.get_app_config("governance")
        publication_model = apps.get_model("governance", "Publication")
    except (LookupError, KeyError):
        return output

    publication_label = _model_label(publication_model)
    for model in app_config.get_models():
        file_fields = [f for f in model._meta.fields if isinstance(f, models.FileField)]
        relation_fields = _related_fields(model, publication_label)
        if not file_fields or not relation_fields:
            continue
        try:
            queryset = model.objects.select_related(*relation_fields).all()
            for obj in queryset:
                if not _visibility_allows_public(obj):
                    continue
                parent = next((getattr(obj, name, None) for name in relation_fields if getattr(obj, name, None)), None)
                if parent is None:
                    continue
                year = getattr(getattr(parent, "fiscal_year", None), "year", None)
                if year not in PUBLIC_BUDGET_YEARS:
                    continue
                status = getattr(parent, "get_status_display", lambda: getattr(parent, "status", "Draft"))()
                notice = (
                    f"Official FY{year} budget source PDF. Parent publication status: {status}. "
                    "A source document being available does not independently publish the financial dataset."
                )
                for field_name, _file_value, filename, url in _pdf_file_fields(model, obj):
                    output.append(_base_item("budget", model, obj, field_name, filename, url, str(year), status, notice))
        except Exception:
            continue
    return output


def get_public_pdf_catalog():
    """Return only registered, publicly visible PDF attachments for the portal."""
    mtef_docs = _public_framework_pdfs()
    budget_docs = _public_budget_pdfs()
    mtef_docs.sort(key=lambda item: (item["period"], item["title"].lower(), item["filename"].lower()))
    budget_docs.sort(key=lambda item: (item["period"], item["title"].lower(), item["filename"].lower()))
    return {
        "mtef_pdf_documents": mtef_docs,
        "budget_pdf_documents": budget_docs,
        "pdf_document_count": len(mtef_docs) + len(budget_docs),
    }


def _find_pdf_object(source_type, object_id, file_field_name):
    if source_type == "mtef":
        app_label, parent_label = "mtef", "mtef.mtefframework"
        allowed = PUBLIC_MTEF_PERIODS
    elif source_type == "budget":
        app_label, parent_label = "governance", "governance.publication"
        allowed = PUBLIC_BUDGET_YEARS
    else:
        raise Http404("Unknown public PDF category.")

    try:
        app_config = apps.get_app_config(app_label)
        for model in app_config.get_models():
            if not any(isinstance(f, models.FileField) for f in model._meta.fields):
                continue
            relation_fields = _related_fields(model, parent_label)
            if not relation_fields:
                continue
            try:
                obj = model.objects.select_related(*relation_fields).filter(pk=object_id).first()
            except Exception:
                continue
            if obj is None or not _visibility_allows_public(obj):
                continue
            parent = next((getattr(obj, name, None) for name in relation_fields if getattr(obj, name, None)), None)
            if parent is None:
                continue
            if source_type == "mtef":
                if (getattr(parent, "start_year", None), getattr(parent, "end_year", None)) not in allowed:
                    continue
            else:
                year = getattr(getattr(parent, "fiscal_year", None), "year", None)
                if year not in allowed:
                    continue
            # Resolve only an actual FileField on this registered document model.
            try:
                selected_field = model._meta.get_field(file_field_name)
            except Exception:
                continue
            if not isinstance(selected_field, models.FileField):
                continue
            file_value = getattr(obj, file_field_name, None)
            if not file_value or not getattr(file_value, "name", ""):
                continue
            filename = PurePosixPath(str(file_value.name)).name
            if PurePosixPath(filename).suffix.lower() != ".pdf":
                continue
            return obj, file_field_name, file_value, filename
    except (LookupError, KeyError):
        pass
    raise Http404("The requested public PDF was not found or is not available.")


@require_GET
def download_public_pdf(request, source_type, object_id, file_field_name):
    """Stream a registered public source PDF as an attachment."""
    _obj, _field_name, file_value, filename = _find_pdf_object(source_type, object_id, file_field_name)
    try:
        handle = file_value.open("rb")
    except Exception as exc:
        raise Http404("The PDF file is currently unavailable.") from exc
    response = FileResponse(handle, as_attachment=True, filename=filename, content_type="application/pdf")
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "public, max-age=300"
    return response


# PUBLIC_MTEF_ALL_DOCUMENT_TYPES_CATALOG_V1
# Keep the existing annual-budget PDF catalogue; expose all official MTEF source file types.
from .public_mtef_documents import get_public_mtef_documents as _get_public_mtef_documents


def get_public_pdf_catalog():
    mtef_documents = _get_public_mtef_documents()
    mtef_pdf_documents = [item for item in mtef_documents if item.get("file_extension") == ".pdf"]
    budget_documents = _public_budget_pdfs()
    mtef_documents.sort(key=lambda item: (item["period"], item["title"].casefold(), item["filename"].casefold()))
    budget_documents.sort(key=lambda item: (item["period"], item["title"].casefold(), item["filename"].casefold()))
    return {
        "mtef_documents": mtef_documents,
        "mtef_document_count": len(mtef_documents),
        "mtef_pdf_documents": mtef_pdf_documents,
        "budget_pdf_documents": budget_documents,
        "pdf_document_count": len(mtef_pdf_documents) + len(budget_documents),
    }
