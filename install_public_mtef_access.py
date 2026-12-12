#!/usr/bin/env python3
"""Install a public read-only MTEF source archive and portal navigation link."""
from datetime import datetime
from pathlib import Path
import shutil
import sys

ROOT = Path.cwd()
if not (ROOT / "manage.py").exists() or not (ROOT / "mtef").is_dir():
    raise SystemExit("Run this installer from the project directory containing manage.py and mtef/.")

PACKAGE = Path(__file__).resolve().parent / "public_mtef_patch_files"
STAMP = datetime.now().strftime("%Y%m%d-%H%M%S")


def backup(path: Path):
    if path.exists():
        target = path.with_name(path.name + f".pre_public_mtef-{STAMP}.bak")
        shutil.copy2(path, target)
        print(f"Backup: {target.relative_to(ROOT)}")


def copy_file(source_rel: str, target_rel: str):
    source = PACKAGE / source_rel
    target = ROOT / target_rel
    target.parent.mkdir(parents=True, exist_ok=True)
    backup(target)
    if source.resolve() != target.resolve():
        shutil.copy2(source, target)
    print(f"Installed: {target_rel}")

# Install Python view and template.
copy_file("mtef/public_archive_views.py", "mtef/public_archive_views.py")
copy_file("mtef/templates/mtef/public_source_archive.html", "mtef/templates/mtef/public_source_archive.html")
copy_file("mtef/management/commands/publish_official_source_material.py", "mtef/management/commands/publish_official_source_material.py")

# Add a public route to the existing MTEF URL module without replacing existing routes.
remaining_urls = ROOT / "mtef" / "remaining_urls.py"
if not remaining_urls.exists():
    raise SystemExit("mtef/remaining_urls.py was not found. No URL route was added.")
text = remaining_urls.read_text(encoding="utf-8")
marker = "# PUBLIC MTEF SOURCE ARCHIVE ROUTE"
if marker not in text:
    backup(remaining_urls)
    text += (
        "\n\n" + marker + "\n"
        "from . import public_archive_views\n"
        "urlpatterns += [\n"
        "    path(\"public/\", public_archive_views.public_mtef_source_archive, name=\"public_source_archive\"),\n"
        "]\n"
    )
    remaining_urls.write_text(text, encoding="utf-8")
    print("Added route: /mtef/public/")
else:
    print("Public MTEF route already installed; skipped.")

# Add navigation from the existing public budget portal.
portal = ROOT / "templates" / "governance" / "public_publication_list.html"
if portal.exists():
    portal_text = portal.read_text(encoding="utf-8")
    link_marker = "PUBLIC_MTEF_SOURCE_ARCHIVE_LINK"
    if link_marker not in portal_text:
        backup(portal)
        link = (
            '\n            <!-- ' + link_marker + ' -->\n'
            '            <a href="{% url \'mtef:public_source_archive\' %}" class="public-link">Public MTEF & Source Documents</a>\n'
        )
        if '<span class="public-header-label">OPEN BUDGET DATA</span>' in portal_text:
            portal_text = portal_text.replace(
                '<span class="public-header-label">OPEN BUDGET DATA</span>',
                '<span class="public-header-label">OPEN BUDGET DATA</span>' + link,
                1,
            )
        elif "<header class=\"public-header\">" in portal_text:
            portal_text = portal_text.replace(
                '<header class="public-header">',
                '<header class="public-header">' + link,
                1,
            )
        portal.write_text(portal_text, encoding="utf-8")
        print("Added public portal navigation link.")
    else:
        print("Public portal navigation link already exists; skipped.")
else:
    print("Warning: root public_publication_list.html not found; the archive remains available at /mtef/public/.")

print("\nPublic MTEF source archive installed.")
print("No database changes were made by the installer.")
print("Next run: python manage.py check")
print("Then preview: python manage.py publish_official_source_material")
print("After reviewing the preview, apply: python manage.py publish_official_source_material --apply --actor Administrator")
