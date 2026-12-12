#!/usr/bin/env python3
"""Add registered MTEF and budget PDF documents to the Public Budget portal."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
import shutil
import sys

ROOT = Path.cwd().resolve()
PATCH = Path(__file__).resolve().parent
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def backup(path: Path):
    if path.exists():
        target = path.with_name(path.name + f".pre_public_pdf_catalog-{STAMP}.bak")
        shutil.copy2(path, target)
        print(f"Backup created: {target.relative_to(ROOT)}")


def copy_file(source_relative: str, target_relative: str):
    source = PATCH / source_relative
    target = ROOT / target_relative
    if not source.is_file():
        raise RuntimeError(f"Patch file missing: {source_relative}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() == source.read_bytes():
        print(f"Already installed: {target_relative}")
        return
    if target.exists():
        backup(target)
    shutil.copy2(source, target)
    print(f"Installed: {target_relative}")


def update_text(path: Path, transform, description: str):
    if not path.exists():
        raise RuntimeError(f"Required file not found: {path.relative_to(ROOT)}")
    original = path.read_text(encoding="utf-8")
    updated = transform(original)
    if updated == original:
        print(f"Already updated: {path.relative_to(ROOT)}")
        return
    backup(path)
    path.write_text(updated, encoding="utf-8")
    print(f"Updated {path.relative_to(ROOT)}: {description}")


def patch_view(text: str) -> str:
    marker = "PUBLIC_PDF_CATALOG_CONTEXT"
    if marker in text:
        return text
    old = '''    return render(
        request,
        "governance/public_publication_list.html",
        {"publications": verified_publications},
    )'''
    new = '''    # PUBLIC_PDF_CATALOG_CONTEXT: registered official MTEF and budget PDFs.
    from mtef.public_pdf_catalog import get_public_pdf_catalog

    context = {"publications": verified_publications}
    context.update(get_public_pdf_catalog())
    return render(
        request,
        "governance/public_publication_list.html",
        context,
    )'''
    if old not in text:
        raise RuntimeError("Could not find the expected public_publication_list render block in governance/views.py.")
    return text.replace(old, new, 1)


def patch_template(text: str) -> str:
    marker = "PUBLIC_MTEF_AND_BUDGET_PDF_LIBRARY"
    if marker in text:
        return text
    footer = '        <footer class="public-footer">'
    if footer not in text:
        raise RuntimeError("Could not find public portal footer insertion point in public_publication_list.html.")
    block = r'''        <!-- PUBLIC_MTEF_AND_BUDGET_PDF_LIBRARY -->
        <style>
            .public-pdf-library{margin-top:24px}
            .public-pdf-library .public-pdf-intro{color:#58677b;line-height:1.6;margin:0 0 18px}
            .public-pdf-group{margin-top:18px}
            .public-pdf-group h3{font-size:17px;color:#17395f;margin:0 0 10px}
            .public-pdf-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:14px}
            .public-pdf-card{min-width:0;border:1px solid #dce6f1;border-radius:12px;background:#fff;padding:16px;box-shadow:0 3px 12px rgba(16,43,82,.05)}
            .public-pdf-card h4{font-size:15px;line-height:1.4;color:#183451;margin:0 0 7px;overflow-wrap:anywhere}
            .public-pdf-meta{font-size:12px;color:#66768a;line-height:1.55;margin:0 0 10px;overflow-wrap:anywhere}
            .public-pdf-note{font-size:12px;color:#71581b;background:#fff9e9;border:1px solid #f0dfb4;border-radius:8px;padding:9px 10px;margin:10px 0 12px;line-height:1.5}
            .public-pdf-badge{display:inline-block;font-size:10px;letter-spacing:.04em;font-weight:800;text-transform:uppercase;border-radius:999px;padding:4px 8px;background:#edf4fc;color:#19538a;margin-bottom:9px}
            .public-pdf-actions{display:flex;flex-wrap:wrap;gap:8px}
            .public-pdf-actions a{display:inline-flex;align-items:center;justify-content:center;text-decoration:none;border-radius:8px;padding:8px 11px;font-size:12px;font-weight:700}
            .public-pdf-view{background:#eaf2fb;color:#124a80}
            .public-pdf-download{background:#17395f;color:#fff}
            .public-pdf-empty{padding:13px 15px;border:1px dashed #c8d4e2;border-radius:10px;color:#65758a;background:#f8fafd;font-size:13px;line-height:1.6}
            .public-pdf-disclaimer{margin-top:16px;padding:12px 14px;background:#f3f6fa;border-radius:9px;color:#53657a;font-size:12px;line-height:1.6}
            @media(max-width:600px){.public-pdf-actions{display:grid;grid-template-columns:1fr 1fr}.public-pdf-actions a{white-space:normal;text-align:center}}
        </style>
        <section class="public-content public-pdf-library" aria-labelledby="public-pdf-library-title">
            <div class="public-section-heading">
                <div>
                    <h2 id="public-pdf-library-title">MTEF and Official Budget PDF Documents</h2>
                    <p>Read or download registered public PDF copies of the State's MTEF and annual budget source documents.</p>
                </div>
                <span class="public-count">{{ pdf_document_count }} PDF{{ pdf_document_count|pluralize }}</span>
            </div>
            <p class="public-pdf-intro">This document library is separate from the downloadable financial dataset. A source PDF may be available for public reference while its planning framework or annual dataset remains in draft status.</p>

            <div class="public-pdf-group">
                <h3>MTEF planning documents</h3>
                {% if mtef_pdf_documents %}
                    <div class="public-pdf-grid">
                        {% for doc in mtef_pdf_documents %}
                            <article class="public-pdf-card">
                                <span class="public-pdf-badge">MTEF PDF · {{ doc.period }}</span>
                                <h4>{{ doc.title }}</h4>
                                <p class="public-pdf-meta">{{ doc.document_type }} · {{ doc.filename }} · Framework status: {{ doc.parent_status }}</p>
                                <p class="public-pdf-note">{{ doc.notice }}</p>
                                <div class="public-pdf-actions">
                                    <a class="public-pdf-view" href="{{ doc.url }}" target="_blank" rel="noopener noreferrer">View PDF</a>
                                    <a class="public-pdf-download" href="{{ doc.download_url }}">Download PDF</a>
                                </div>
                            </article>
                        {% endfor %}
                    </div>
                {% else %}
                    <div class="public-pdf-empty">No PDF files are currently attached to the registered MTEF planning periods. The existing EFU-FSP-BPS Excel and Word source documents remain available through the <a href="{% url 'mtef:public_source_archive' %}">Public MTEF Source Library</a>. Any MTEF PDF uploaded and made public later will appear here automatically.</div>
                {% endif %}
            </div>

            <div class="public-pdf-group">
                <h3>Annual approved and revised budget source PDFs</h3>
                {% if budget_pdf_documents %}
                    <div class="public-pdf-grid">
                        {% for doc in budget_pdf_documents %}
                            <article class="public-pdf-card">
                                <span class="public-pdf-badge">Budget source PDF · FY{{ doc.period }}</span>
                                <h4>{{ doc.title }}</h4>
                                <p class="public-pdf-meta">{{ doc.document_type }} · {{ doc.filename }} · Publication status: {{ doc.parent_status }}</p>
                                <p class="public-pdf-note">{{ doc.notice }}</p>
                                <div class="public-pdf-actions">
                                    <a class="public-pdf-view" href="{{ doc.url }}" target="_blank" rel="noopener noreferrer">View PDF</a>
                                    <a class="public-pdf-download" href="{{ doc.download_url }}">Download PDF</a>
                                </div>
                            </article>
                        {% endfor %}
                    </div>
                {% else %}
                    <div class="public-pdf-empty">No public FY2025/FY2026 budget source PDFs were found. Check that the documents are registered and their document-level visibility is public.</div>
                {% endif %}
            </div>

            <p class="public-pdf-disclaimer"><strong>Publication status:</strong> PDF availability is for source-document transparency only. It does not change an MTEF framework's Draft/Approved status or replace the annual budget dataset's formal publication and integrity-verification process. National and State planning assumptions remain separately identified, and source discrepancies remain disclosed.</p>
        </section>

'''
    return text.replace(footer, block + footer, 1)


def patch_urls(text: str) -> str:
    marker = "PUBLIC_MTEF_BUDGET_PDF_DOWNLOAD_ROUTE"
    if marker in text:
        return text
    if "from django.urls import path" not in text:
        raise RuntimeError("mtef/remaining_urls.py does not import django.urls.path.")
    block = '''\n\n# PUBLIC_MTEF_BUDGET_PDF_DOWNLOAD_ROUTE\nfrom . import public_pdf_catalog\nurlpatterns += [\n    path(\n        "public/pdf/<str:source_type>/<int:object_id>/<str:file_field_name>/download/",\n        public_pdf_catalog.download_public_pdf,\n        name="public_pdf_download",\n    ),\n]\n'''
    return text.rstrip() + block


def main() -> int:
    if not (ROOT / "manage.py").is_file() or not (ROOT / "governance" / "views.py").is_file():
        print("ERROR: Run this installer from the project folder containing manage.py and governance/.", file=sys.stderr)
        return 2
    if not (ROOT / "mtef" / "remaining_urls.py").is_file():
        print("ERROR: mtef/remaining_urls.py not found. Install the Public MTEF Source Release patch first.", file=sys.stderr)
        return 2

    copy_file("public_pdf_catalog.py", "mtef/public_pdf_catalog.py")
    update_text(ROOT / "governance" / "views.py", patch_view, "added public MTEF/budget PDF catalog to the portal view")
    update_text(ROOT / "templates" / "governance" / "public_publication_list.html", patch_template, "added styled PDF document library to Public Budget page")
    update_text(ROOT / "mtef" / "remaining_urls.py", patch_urls, "added secure public PDF download endpoint")

    print("\nPublic MTEF and budget PDF catalog installed.")
    print("Only registered PDF attachments from the approved source-document models are listed.")
    print("No database records, statuses, financial figures, migrations, or media files were changed.")
    print("Next: python manage.py check")
    print("Then restart with: python manage.py runserver")
    print("Open: http://127.0.0.1:8000/governance/public/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
