"""Public read-only catalogue for official MTEF source documents.

Lists the source workbook/report names stored in MTEFFramework.official_source_data,
resolves their real files under MEDIA_ROOT, and also discovers any FileField-based
MTEF document models related to MTEFFramework. Draft status is shown, never changed.
"""
from __future__ import annotations

import mimetypes
import re
from pathlib import Path, PurePosixPath

from django.apps import apps
from django.conf import settings
from django.core.files.storage import default_storage
from django.db import models
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.decorators.http import require_GET


PUBLIC_MTEF_PERIODS = {(2025, 2027), (2026, 2028), (2027, 2029)}
SOURCE_KEYS = {
    "source_workbook": "Official EFU-FSP-BPS workbook",
    "source_document": "Official EFU-FSP-BPS supporting report",
}
ALLOWED_SUFFIXES = {".pdf", ".docx", ".doc", ".xlsx", ".xls", ".csv", ".pptx"}


def _normalise_name(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(value or "").casefold())


def _display_status(framework) -> str:
    getter = getattr(framework, "get_status_display", None)
    if callable(getter):
        try:
            return str(getter())
        except Exception:
            pass
    return str(getattr(framework, "status", "Draft"))


def _locate_media_file(source_name: str, framework=None) -> str | None:
    """
    Resolve an official source filename using Django's configured storage.

    First checks the supplied storage path, then checks MTEFDocument
    records associated with the framework, and finally uses the local
    MEDIA_ROOT fallback for local development.
    """
    if not source_name:
        return None

    raw_value = str(source_name).replace("\\", "/")
    raw_path = PurePosixPath(raw_value)

    # Reject unsafe paths.
    if raw_path.is_absolute() or ".." in raw_path.parts:
        return None

    raw = raw_path.as_posix()

    # First, check whether the supplied path already exists in storage.
    try:
        if default_storage.exists(raw):
            return raw
    except Exception:
        pass

    wanted_filename = PurePosixPath(raw).name
    wanted = _normalise_name(wanted_filename)

    if not wanted:
        return None

    # Resolve filename-only references through documents linked
    # to this particular MTEF framework.
    if framework is not None:
        MTEFDocument = apps.get_model("mtef", "MTEFDocument")

        linked_documents = (
            MTEFDocument.objects
            .filter(framework_id=framework.pk)
            .exclude(file="")
            .only("file")
        )

        linked_matches = []

        for document in linked_documents:
            stored_file = document.file
            stored_name = stored_file.name

            if not stored_name:
                continue

            stored_filename = PurePosixPath(stored_name).name

            if _normalise_name(stored_filename) != wanted:
                continue

            if stored_file.storage.exists(stored_name):
                linked_matches.append(stored_name)

        linked_matches = list(dict.fromkeys(linked_matches))

        if len(linked_matches) == 1:
            return linked_matches[0]

        if len(linked_matches) > 1:
            exact_matches = [
                item for item in linked_matches
                if PurePosixPath(item).name.casefold()
                == wanted_filename.casefold()
            ]

            if len(exact_matches) == 1:
                return exact_matches[0]

            # Do not select an ambiguous document.
            return None

    # Fallback for local development using MEDIA_ROOT.
    media_root = Path(settings.MEDIA_ROOT)

    if not media_root.exists():
        return None

    matches: list[str] = []

    try:
        for candidate in media_root.rglob("*"):
            if not candidate.is_file():
                continue

            if candidate.suffix.lower() not in ALLOWED_SUFFIXES:
                continue

            if _normalise_name(candidate.name) == wanted:
                matches.append(
                    candidate.relative_to(media_root).as_posix()
                )

    except (OSError, PermissionError):
        return None

    if not matches:
        return None

    matches.sort(
        key=lambda item: (
            0 if item.startswith("2026/11/") else 1,
            len(item),
            item.casefold(),
        )
    )

    return matches[0]

def _file_item(framework, source_key: str, source_name: str, relative_path: str) -> dict:
    filename = PurePosixPath(relative_path).name
    suffix = PurePosixPath(filename).suffix.lower()
    period = f"{framework.start_year}–{framework.end_year}"
    status = _display_status(framework)
    title = SOURCE_KEYS[source_key]
    url = reverse("mtef:public_mtef_source_download", kwargs={
        "framework_id": framework.pk,
        "source_key": source_key,
    })
    return {
        "kind": "MTEF source document",
        "framework_id": framework.pk,
        "source_key": source_key,
        "title": title,
        "filename": filename,
        "file_name": filename,
        "document_type": suffix.lstrip(".").upper() or "Source file",
        "file_extension": suffix,
        "format_label": suffix.lstrip(".").upper() or "FILE",
        "period": f"{framework.start_year}–{framework.end_year}",
        "parent_status": status,
        "notice": (
            f"Official source material released for public reference. The associated "
            f"MTEF period remains {status}; public access does not mean the framework "
            "has been approved or that its financial schedules have been certified."
        ),
        "url": url + "?inline=1" if suffix == ".pdf" else url,
        "view_url": url + "?inline=1" if suffix == ".pdf" else "",
        "download_url": url,
        "is_source_manifest_file": True,
    }


def _model_visibility_allows_public(obj) -> bool:
    """Respect document-level public flags when a file-backed document model exists."""
    explicit = False
    for name in ("is_public", "public", "publicly_available"):
        try:
            field = obj._meta.get_field(name)
        except Exception:
            continue
        if isinstance(field, models.BooleanField):
            explicit = True
            if not bool(getattr(obj, name, False)):
                return False
    for name in ("visibility", "access_level"):
        try:
            field = obj._meta.get_field(name)
        except Exception:
            continue
        if getattr(field, "choices", None):
            explicit = True
            if str(getattr(obj, name, "")).strip().upper() not in {"PUBLIC", "PUBLISHED", "PUBLICLY_AVAILABLE"}:
                return False
    return True if explicit else True


def _related_framework_fields(model, framework_model) -> list[str]:
    label = framework_model._meta.label_lower
    fields = []
    for field in model._meta.fields:
        if not getattr(field, "many_to_one", False):
            continue
        remote = getattr(getattr(field, "remote_field", None), "model", None)
        if remote is not None and remote._meta.label_lower == label:
            fields.append(field.name)
    return fields


def get_public_mtef_documents() -> list[dict]:
    """Return public MTEF source docs (PDF, Word, Excel, etc.) for the portal."""
    try:
        Framework = apps.get_model("mtef", "MTEFFramework")
    except LookupError:
        return []

    documents: list[dict] = []
    seen: set[tuple[int, str]] = set()
    frameworks = Framework.objects.filter(
        start_year__in=[2025, 2026, 2027],
        end_year__in=[2027, 2028, 2029],
    ).order_by("start_year")

    # 1) Official source workbook/report references stored in the imported manifest.
    for framework in frameworks:
        if (framework.start_year, framework.end_year) not in PUBLIC_MTEF_PERIODS:
            continue
        source = getattr(framework, "official_source_data", None) or {}
        if not isinstance(source, dict):
            continue
        for source_key, title in SOURCE_KEYS.items():
            source_name = source.get(source_key)
            relative_path = (
    _locate_media_file(source_name, framework=framework)
    if source_name else None
)
            if not relative_path:
                continue
            item = _file_item(framework, source_key, source_name, relative_path)
            item["title"] = title
            dedupe = (framework.pk, _normalise_name(item["filename"]))
            if dedupe not in seen:
                seen.add(dedupe)
                documents.append(item)

    # 2) Any additional MTEF FileField records connected to a framework.
    try:
        app_config = apps.get_app_config("mtef")
        for model in app_config.get_models():
            if model is Framework:
                continue
            file_fields = [field for field in model._meta.fields if isinstance(field, models.FileField)]
            relations = _related_framework_fields(model, Framework)
            if not file_fields or not relations:
                continue
            try:
                queryset = model.objects.select_related(*relations).all()
                for obj in queryset:
                    if not _model_visibility_allows_public(obj):
                        continue
                    parent = next((getattr(obj, name, None) for name in relations if getattr(obj, name, None)), None)
                    if parent is None or (parent.start_year, parent.end_year) not in PUBLIC_MTEF_PERIODS:
                        continue
                    status = _display_status(parent)
                    for field in file_fields:
                        value = getattr(obj, field.name, None)
                        if not value or not getattr(value, "name", ""):
                            continue
                        filename = PurePosixPath(str(value.name)).name
                        suffix = PurePosixPath(filename).suffix.lower()
                        if suffix not in ALLOWED_SUFFIXES:
                            continue
                        dedupe = (parent.pk, _normalise_name(filename))
                        if dedupe in seen:
                            continue
                        try:
                            url = value.url
                        except Exception:
                            continue
                        title = next((str(getattr(obj, name)) for name in ("title", "document_title", "name", "label") if getattr(obj, name, None)), filename)
                        period = f"{parent.start_year}–{parent.end_year}"
                        download_url = url
                        documents.append({
                            "kind": "MTEF uploaded document",
                            "framework_id": parent.pk,
                            "title": title,
                            "filename": filename,
                            "file_name": filename,
                            "document_type": suffix.lstrip(".").upper(),
                            "file_extension": suffix,
                            "format_label": suffix.lstrip(".").upper(),
                            "period": period,
                            "parent_status": status,
                            "notice": f"Public source document for the {period} MTEF period. Framework status: {status}. Public access does not indicate approval.",
                            "url": url if suffix == ".pdf" else download_url,
                            "view_url": url if suffix == ".pdf" else "",
                            "download_url": download_url,
                            "is_source_manifest_file": False,
                        })
                        seen.add(dedupe)
            except Exception:
                # A third-party/optional document model must not break the public portal.
                continue
    except (LookupError, KeyError):
        pass

    documents.sort(key=lambda item: (item["period"], item["title"].casefold(), item["filename"].casefold()))
    return documents


@require_GET
def download_public_mtef_source(request, framework_id: int, source_key: str):
    """Serve only the two allow-listed source files from an eligible MTEF manifest."""
    if source_key not in SOURCE_KEYS:
        raise Http404("Unknown MTEF source document.")
    try:
        Framework = apps.get_model("mtef", "MTEFFramework")
    except LookupError as exc:
        raise Http404("MTEF framework is unavailable.") from exc
    framework = get_object_or_404(Framework, pk=framework_id)
    if (framework.start_year, framework.end_year) not in PUBLIC_MTEF_PERIODS:
        raise Http404("This MTEF period is not part of the public source library.")
    source = getattr(framework, "official_source_data", None) or {}
    if not isinstance(source, dict):
        raise Http404("The official source manifest is unavailable.")
    source_name = source.get(source_key)
    relative_path = (
    _locate_media_file(source_name, framework=framework)
    if source_name else None
)
    if not relative_path:
        raise Http404("The registered source file could not be found in the media library.")
    try:
        handle = default_storage.open(relative_path, "rb")
    except Exception as exc:
        raise Http404("The MTEF source file is currently unavailable.") from exc

    filename = PurePosixPath(relative_path).name
    suffix = PurePosixPath(filename).suffix.lower()
    content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    inline = request.GET.get("inline") == "1" and suffix == ".pdf"
    response = FileResponse(handle, as_attachment=not inline, filename=filename, content_type=content_type)
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "public, max-age=300"
    return response
