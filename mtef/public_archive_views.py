from django.apps import apps
from django.db import models
from django.shortcuts import render

from .models import MTEFFramework
from .views import _official_mtef_workspace_context


PUBLIC_MTEF_PERIODS = {(2025, 2027), (2026, 2028), (2027, 2029)}
PUBLIC_BUDGET_YEARS = {2025, 2026}


def _document_metadata(model, obj, kind):
    """Build a safe, template-friendly representation of a registered source file."""
    file_value = None
    file_name = ""
    file_url = ""
    for field in model._meta.get_fields():
        if not getattr(field, "concrete", False):
            continue
        try:
            is_file = isinstance(field, models.FileField)
        except Exception:
            is_file = False
        if not is_file:
            continue
        candidate = getattr(obj, field.name, None)
        if candidate:
            file_value = candidate
            file_name = getattr(candidate, "name", "") or ""
            try:
                file_url = candidate.url
            except Exception:
                file_url = ""
            break

    if not file_url:
        return None

    title = ""
    for name in ("title", "document_title", "name", "label"):
        value = getattr(obj, name, None)
        if value:
            title = str(value)
            break
    if not title:
        title = file_name.rsplit("/", 1)[-1] or "Official source document"

    doc_type = "Source document"
    getter = getattr(obj, "get_document_type_display", None)
    if callable(getter):
        try:
            doc_type = getter() or doc_type
        except Exception:
            pass
    else:
        for name in ("document_type", "doc_type", "category"):
            value = getattr(obj, name, None)
            if value:
                doc_type = str(value)
                break

    public_flag = None
    for name in ("is_public", "public", "publicly_available"):
        if hasattr(obj, name):
            public_flag = bool(getattr(obj, name))
            break

    return {
        "title": title,
        "file_name": file_name.rsplit("/", 1)[-1],
        "url": file_url,
        "document_type": doc_type,
        "kind": kind,
        "already_public": public_flag,
        "object_id": obj.pk,
    }


def _registered_documents():
    """Expose only source documents attached to the specified official periods."""
    documents = []
    notes = []

    # MTEF source workbooks and reports for the two registered periods.
    try:
        MTEFDocument = apps.get_model("mtef", "MTEFDocument")
    except LookupError:
        MTEFDocument = None

    if MTEFDocument is not None:
        relation = None
        for field_name in ("framework", "mtef_framework"):
            try:
                MTEFDocument._meta.get_field(field_name)
                relation = field_name
                break
            except Exception:
                continue
        if relation:
            for obj in MTEFDocument.objects.select_related(relation).all():
                parent = getattr(obj, relation, None)
                if not parent or (parent.start_year, parent.end_year) not in PUBLIC_MTEF_PERIODS:
                    continue
                item = _document_metadata(MTEFDocument, obj, "MTEF source document")
                if item:
                    item["period"] = f"{parent.start_year}–{parent.end_year}"
                    item["parent_status"] = getattr(parent, "get_status_display", lambda: parent.status)()
                    item["notice"] = (
                        "Public source reference. This planning framework remains in draft status; "
                        "the document is not a portal-certified MTEF approval."
                    )
                    documents.append(item)
        else:
            notes.append("The MTEF document model has no recognised framework relation; its files were not listed.")
    else:
        notes.append("MTEF document model was not available; only extracted source schedules can be shown.")

    # Approved/revised annual budget PDFs. A draft FY2025 publication may expose its source PDFs
    # here, but this does not publish or approve the financial dataset itself.
    try:
        PublicationDocument = apps.get_model("governance", "PublicationDocument")
    except LookupError:
        PublicationDocument = None

    if PublicationDocument is not None:
        relation = None
        for field_name in ("publication", "budget_publication"):
            try:
                PublicationDocument._meta.get_field(field_name)
                relation = field_name
                break
            except Exception:
                continue
        if relation:
            for obj in PublicationDocument.objects.select_related(relation).all():
                parent = getattr(obj, relation, None)
                fiscal_year = getattr(getattr(parent, "fiscal_year", None), "year", None)
                if not parent or fiscal_year not in PUBLIC_BUDGET_YEARS:
                    continue
                item = _document_metadata(PublicationDocument, obj, "Budget publication PDF")
                if item:
                    item["period"] = str(fiscal_year)
                    status = getattr(parent, "status", "DRAFT")
                    item["parent_status"] = status
                    if status == "PUBLISHED":
                        item["notice"] = "This document belongs to a budget publication already released through the portal."
                    else:
                        item["notice"] = (
                            "Official source PDF released for public reference. The parent budget dataset "
                            "has not completed the portal publication workflow and is not represented as published."
                        )
                    documents.append(item)
        else:
            notes.append("The publication document model has no recognised publication relation; its files were not listed.")
    else:
        notes.append("Budget publication document model was not available; the published FY2026 dataset remains accessible separately.")

    # Keep deterministic ordering and avoid duplicate file URLs.
    unique = {}
    for item in documents:
        unique[(item["kind"], item["url"])] = item
    result = list(unique.values())
    result.sort(key=lambda item: (item["kind"], item["period"], item["title"].lower()))
    return result, notes


def public_mtef_source_archive(request):
    """Public, read-only source archive. Drafts remain visibly labelled as drafts."""
    frameworks = []
    for framework in MTEFFramework.objects.all().order_by("start_year"):
        source = getattr(framework, "official_source_data", None) or {}
        item = {
            "framework": framework,
            "source_available": bool(source),
            "source_context": _official_mtef_workspace_context(framework),
        }
        frameworks.append(item)

    documents, document_notes = _registered_documents()
    from .public_mtef_documents import get_public_mtef_documents
    source_manifest_documents = get_public_mtef_documents()
    for source_doc in source_manifest_documents:
        documents.append({
            "title": source_doc["title"],
            "file_name": source_doc["filename"],
            "url": source_doc["url"],
            "document_type": source_doc["document_type"],
            "kind": "MTEF source document",
            "period": source_doc["period"],
            "parent_status": source_doc["parent_status"],
            "notice": source_doc["notice"],
        })
    # The manifest-backed source files are explicitly released for public reference;
    # framework approval status remains unchanged and visible on each card.
    source_documents_count = len(documents)
    document_notes = [note for note in document_notes if "MTEF document model was not available" not in note]
    context = {
        "page_title": "Public MTEF and Budget Source Documents",
        "frameworks": frameworks,
        "source_documents": documents,
        "document_notes": document_notes,
        "published_budget_url": "/governance/public/",
    }
    return render(request, "mtef/public_source_archive.html", context)
