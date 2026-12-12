#!/usr/bin/env python3
"""Install the public MTEF source-document catalogue (all common file types)."""
from datetime import datetime
from pathlib import Path
import shutil
import sys

ROOT = Path.cwd()
if not (ROOT / "manage.py").is_file() or not (ROOT / "mtef").is_dir():
    raise SystemExit("Run this installer from the project directory containing manage.py and mtef/.")

PACKAGE = Path(__file__).resolve().parent
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def backup(path: Path):
    if path.exists():
        target = path.with_name(path.name + f".pre_public_mtef_docs-{STAMP}.bak")
        shutil.copy2(path, target)
        print(f"Backup: {target.relative_to(ROOT)}")


def install_file(source_rel: str, target_rel: str):
    source = PACKAGE / source_rel
    target = ROOT / target_rel
    if not source.is_file():
        raise SystemExit(f"Patch file missing: {source_rel}")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() == source.read_bytes():
        print(f"Already current: {target_rel}")
        return
    backup(target)
    shutil.copy2(source, target)
    print(f"Installed: {target_rel}")


def replace_once(path: Path, old: str, new: str, label: str):
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"Already installed: {label}")
        return
    if old not in text:
        raise SystemExit(f"Could not find expected anchor for {label} in {path.relative_to(ROOT)}. No further files changed.")
    backup(path)
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"Updated: {label}")


# 1) Install shared MTEF file resolver/catalogue and append a safe catalogue override.
install_file("mtef/public_mtef_documents.py", "mtef/public_mtef_documents.py")

catalog = ROOT / "mtef" / "public_pdf_catalog.py"
if not catalog.exists():
    raise SystemExit("mtef/public_pdf_catalog.py not found. Install the public PDF catalogue patch first.")
catalog_text = catalog.read_text(encoding="utf-8")
marker = "# PUBLIC_MTEF_ALL_DOCUMENT_TYPES_CATALOG_V1"
if marker not in catalog_text:
    appendix = '''\n\n# PUBLIC_MTEF_ALL_DOCUMENT_TYPES_CATALOG_V1\n# Keep the existing annual-budget PDF catalogue; expose all official MTEF source file types.\nfrom .public_mtef_documents import get_public_mtef_documents as _get_public_mtef_documents\n\n\ndef get_public_pdf_catalog():\n    mtef_documents = _get_public_mtef_documents()\n    mtef_pdf_documents = [item for item in mtef_documents if item.get("file_extension") == ".pdf"]\n    budget_documents = _public_budget_pdfs()\n    mtef_documents.sort(key=lambda item: (item["period"], item["title"].casefold(), item["filename"].casefold()))\n    budget_documents.sort(key=lambda item: (item["period"], item["title"].casefold(), item["filename"].casefold()))\n    return {\n        "mtef_documents": mtef_documents,\n        "mtef_document_count": len(mtef_documents),\n        "mtef_pdf_documents": mtef_pdf_documents,\n        "budget_pdf_documents": budget_documents,\n        "pdf_document_count": len(mtef_pdf_documents) + len(budget_documents),\n    }\n'''
    backup(catalog)
    catalog.write_text(catalog_text + appendix, encoding="utf-8")
    print("Updated: public MTEF catalogue now includes Word, Excel and PDF files.")
else:
    print("Already installed: all-file-type public MTEF catalogue.")

# 2) Add a direct, controlled download route for source-manifest files.
urls = ROOT / "mtef" / "remaining_urls.py"
if not urls.exists():
    raise SystemExit("mtef/remaining_urls.py not found.")
urls_text = urls.read_text(encoding="utf-8")
route_marker = "# PUBLIC_MTEF_SOURCE_DOCUMENT_DOWNLOAD_ROUTE_V1"
if route_marker not in urls_text:
    route = '''\n\n# PUBLIC_MTEF_SOURCE_DOCUMENT_DOWNLOAD_ROUTE_V1\nfrom . import public_mtef_documents\nurlpatterns += [\n    path(\n        "public/source/<int:framework_id>/<str:source_key>/download/",\n        public_mtef_documents.download_public_mtef_source,\n        name="public_mtef_source_download",\n    ),\n]\n'''
    backup(urls)
    urls.write_text(urls_text + route, encoding="utf-8")
    print("Added: public MTEF source-file download route.")
else:
    print("Already installed: public MTEF source-file download route.")

# 3) Ensure the dedicated public MTEF source archive also receives the source-file list.
archive_view = ROOT / "mtef" / "public_archive_views.py"
if archive_view.exists():
    anchor = '    documents, document_notes = _registered_documents()\n'
    replacement = '''    documents, document_notes = _registered_documents()\n    from .public_mtef_documents import get_public_mtef_documents\n    source_manifest_documents = get_public_mtef_documents()\n    for source_doc in source_manifest_documents:\n        documents.append({\n            "title": source_doc["title"],\n            "file_name": source_doc["filename"],\n            "url": source_doc["url"],\n            "document_type": source_doc["document_type"],\n            "kind": "MTEF source document",\n            "period": source_doc["period"],\n            "parent_status": source_doc["parent_status"],\n            "notice": source_doc["notice"],\n        })\n    # The manifest-backed source files are explicitly released for public reference;\n    # framework approval status remains unchanged and visible on each card.\n    source_documents_count = len(documents)\n    document_notes = [note for note in document_notes if "MTEF document model was not available" not in note]\n'''
    if 'source_documents_count = len(documents)' in archive_view.read_text(encoding="utf-8"):
        print("Already installed: public source archive manifest fallback.")
    else:
        replace_once(archive_view, anchor, replacement, "public source archive manifest fallback")
else:
    print("Warning: mtef/public_archive_views.py not found; main public budget catalogue remains available.")

# 4) Update the public budget portal MTEF area to list all source file types, not PDFs only.
portal = ROOT / "templates" / "governance" / "public_publication_list.html"
if not portal.exists():
    raise SystemExit("templates/governance/public_publication_list.html not found.")
portal_text = portal.read_text(encoding="utf-8")
start_marker = "        <!-- PUBLIC_MTEF_AND_BUDGET_PDF_LIBRARY -->"
footer_anchor = "        <footer class=\"public-footer\">"
start = portal_text.find(start_marker)
footer = portal_text.find(footer_anchor, start + len(start_marker)) if start >= 0 else -1
if start < 0 or footer < 0:
    raise SystemExit("Could not locate the public MTEF/Budget document-library section and footer in the public portal template.")
new_block = '''        <!-- PUBLIC_MTEF_AND_BUDGET_PDF_LIBRARY -->\n        <style>\n            .public-pdf-library{margin-top:24px}\n            .public-pdf-library .public-pdf-intro{color:#58677b;line-height:1.6;margin:0 0 18px}\n            .public-pdf-group{margin-top:18px}\n            .public-pdf-group h3{font-size:17px;color:#17395f;margin:0 0 10px}\n            .public-pdf-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:14px}\n            .public-pdf-card{min-width:0;border:1px solid #dce6f1;border-radius:12px;background:#fff;padding:16px;box-shadow:0 3px 12px rgba(16,43,82,.05)}\n            .public-pdf-card h4{font-size:15px;line-height:1.4;color:#183451;margin:0 0 7px;overflow-wrap:anywhere}\n            .public-pdf-meta{font-size:12px;color:#66768a;line-height:1.55;margin:0 0 10px;overflow-wrap:anywhere}\n            .public-pdf-note{font-size:12px;color:#71581b;background:#fff9e9;border:1px solid #f0dfb4;border-radius:8px;padding:9px 10px;margin:10px 0 12px;line-height:1.5}\n            .public-pdf-badge{display:inline-block;font-size:10px;letter-spacing:.04em;font-weight:800;text-transform:uppercase;border-radius:999px;padding:4px 8px;background:#edf4fc;color:#19538a;margin-bottom:9px}\n            .public-pdf-actions{display:flex;flex-wrap:wrap;gap:8px}\n            .public-pdf-actions a{display:inline-flex;align-items:center;justify-content:center;text-decoration:none;border-radius:8px;padding:8px 11px;font-size:12px;font-weight:700}\n            .public-pdf-view{background:#eaf2fb;color:#124a80}.public-pdf-download{background:#17395f;color:#fff}\n            .public-pdf-empty{padding:13px 15px;border:1px dashed #c8d4e2;border-radius:10px;color:#65758a;background:#f8fafd;font-size:13px;line-height:1.6}\n            .public-pdf-disclaimer{margin-top:16px;padding:12px 14px;background:#f3f6fa;border-radius:9px;color:#53657a;font-size:12px;line-height:1.6}\n            @media(max-width:600px){.public-pdf-actions{display:grid;grid-template-columns:1fr 1fr}.public-pdf-actions a{white-space:normal;text-align:center}}\n        </style>\n        <section class="public-content public-pdf-library" aria-labelledby="public-pdf-library-title">\n            <div class="public-section-heading">\n                <div>\n                    <h2 id="public-pdf-library-title">Public MTEF Documents and Official Budget PDFs</h2>\n                    <p>Access the official MTEF workbooks, supporting reports and annual budget PDF publications.</p>\n                </div>\n                <span class="public-count">{{ mtef_document_count }} MTEF document{{ mtef_document_count|pluralize }} · {{ budget_pdf_documents|length }} budget PDF{{ budget_pdf_documents|length|pluralize }}</span>\n            </div>\n            <p class="public-pdf-intro">MTEF source documents are made available for public reference. Each planning period's Draft or Approved status is shown separately; document access does not itself approve the framework or certify the financial schedules.</p>\n\n            <div class="public-pdf-group">\n                <h3>MTEF planning documents</h3>\n                {% if mtef_documents %}\n                    <div class="public-pdf-grid">\n                        {% for doc in mtef_documents %}\n                            <article class="public-pdf-card">\n                                <span class="public-pdf-badge">MTEF {{ doc.format_label }} · {{ doc.period }} · {{ doc.parent_status }}</span>\n                                <h4>{{ doc.title }}</h4>\n                                <p class="public-pdf-meta">{{ doc.document_type }} · {{ doc.filename }} · Framework status: {{ doc.parent_status }}</p>\n                                <p class="public-pdf-note">{{ doc.notice }}</p>\n                                <div class="public-pdf-actions">\n                                    {% if doc.file_extension == ".pdf" and doc.view_url %}<a class="public-pdf-view" href="{{ doc.view_url }}" target="_blank" rel="noopener noreferrer">View PDF</a>{% endif %}\n                                    <a class="public-pdf-download" href="{{ doc.download_url }}" {% if doc.file_extension != ".pdf" %}download{% endif %}>Download {{ doc.format_label }}</a>\n                                </div>\n                            </article>\n                        {% endfor %}\n                    </div>\n                {% else %}\n                    <div class="public-pdf-empty">No MTEF source files could be resolved in the media library. Confirm that the four registered EFU-FSP-BPS files exist under the project's media directory. The MTEF frameworks themselves remain visible in the Public MTEF Source Library.</div>\n                {% endif %}\n            </div>\n\n            <div class="public-pdf-group">\n                <h3>Annual approved and revised budget source PDFs</h3>\n                {% if budget_pdf_documents %}\n                    <div class="public-pdf-grid">\n                        {% for doc in budget_pdf_documents %}\n                            <article class="public-pdf-card">\n                                <span class="public-pdf-badge">Budget source PDF · FY{{ doc.period }}</span>\n                                <h4>{{ doc.title }}</h4>\n                                <p class="public-pdf-meta">{{ doc.document_type }} · {{ doc.filename }} · Publication status: {{ doc.parent_status }}</p>\n                                <p class="public-pdf-note">{{ doc.notice }}</p>\n                                <div class="public-pdf-actions">\n                                    <a class="public-pdf-view" href="{{ doc.url }}" target="_blank" rel="noopener noreferrer">View PDF</a>\n                                    <a class="public-pdf-download" href="{{ doc.download_url }}">Download PDF</a>\n                                </div>\n                            </article>\n                        {% endfor %}\n                    </div>\n                {% else %}\n                    <div class="public-pdf-empty">No public FY2025/FY2026 budget source PDFs were found. Check that the documents are registered and their document-level visibility is public.</div>\n                {% endif %}\n            </div>\n\n            <p class="public-pdf-disclaimer"><strong>Publication status:</strong> Source-document availability is separate from approval of an MTEF framework or formal publication of an annual budget dataset. Draft status and unresolved source discrepancies remain disclosed.</p>\n        </section>\n\n'''
current_block = portal_text[start:footer]
if "{{ mtef_document_count }}" in current_block and "Download {{ doc.format_label }}" in current_block:
    print("Already installed: public budget portal lists all MTEF document formats.")
else:
    backup(portal)
    portal.write_text(portal_text[:start] + new_block + portal_text[footer:], encoding="utf-8")
    print("Updated: public budget portal now lists PDF, Word and Excel MTEF files.")

print("\nPublic MTEF document catalogue installed.")
print("No database migration or framework-status change is required.")
print("Next: python manage.py check")
print("Then verify: python manage.py shell -c 'from mtef.public_mtef_documents import get_public_mtef_documents; print(len(get_public_mtef_documents())); [print(d[\"period\"], d[\"title\"], d[\"filename\"]) for d in get_public_mtef_documents()]'")
