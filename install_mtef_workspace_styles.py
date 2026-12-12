#!/usr/bin/env python3
"""Install scoped styling for the Zamfara MTEF review and source-data pages.

Run from the Django project root (the directory containing manage.py).
The installer backs up every modified file and is safe to run more than once.
It does not edit the database, migrations, media files, or annual budget data.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

MARKER = "/* ZAMFARA_MTEF_WORKSPACE_STYLES_END */"


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.name}.pre_mtef_ui_styles-{stamp}.bak")
    shutil.copy2(path, target)
    print(f"Backup created: {target}")
    return target


def django_template_path(template_name: str, fallback: Path) -> Path:
    """Resolve the actual selected Django template where possible."""
    try:
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django  # type: ignore
        django.setup()
        from django.template.loader import get_template  # type: ignore

        template = get_template(template_name)
        origin_name = getattr(getattr(template, "origin", None), "name", None)
        if origin_name:
            resolved = Path(origin_name).resolve()
            if resolved.is_file():
                print(f"Resolved active template {template_name}: {resolved}")
                return resolved
    except Exception as exc:  # Fall back to the app template, but state why.
        print(f"Note: Django template resolution unavailable ({exc}); checking expected app template.")

    if fallback.is_file():
        print(f"Using app template: {fallback.resolve()}")
        return fallback.resolve()
    raise FileNotFoundError(
        f"Could not find the active template {template_name!r}. Expected {fallback}."
    )


def add_review_class(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    if "mtef-official-review" in text:
        print("Review page root class already present.")
        return False

    updated, count = re.subn(
        r'class=(?P<q>[\'"])app-shell(?P=q)',
        lambda m: f'class={m.group("q")}app-shell mtef-official-review{m.group("q")}',
        text,
        count=1,
    )
    if count != 1:
        raise RuntimeError(
            f"Could not find the expected app-shell root in {path}; no template change made."
        )
    backup(path)
    path.write_text(updated, encoding="utf-8")
    print("Added scoped styling hook to the official MTEF review page.")
    return True


def style_source_panels(path: Path) -> bool:
    text = path.read_text(encoding="utf-8")
    start = "<!-- OFFICIAL MTEF SOURCE DATA START -->"
    end = "<!-- OFFICIAL MTEF SOURCE DATA END -->"
    if start not in text or end not in text:
        print("Official source-data marker block not found in framework detail template; skipped.")
        return False

    a = text.index(start)
    b = text.index(end, a) + len(end)
    block = text[a:b]
    if "mtef-source-data-panel" in block:
        print("MTEF source-data panels already have styling classes.")
        return False

    block2, count = re.subn(
        r'<section class="panel"(?=\s+style="margin-top:\s*24px;\s*padding:\s*20px;")',
        '<section class="panel mtef-source-data-panel"',
        block,
    )
    if count < 4:
        raise RuntimeError(
            f"Expected at least four official source-data panels, found {count}; no template change made."
        )
    updated = text[:a] + block2 + text[b:]
    backup(path)
    path.write_text(updated, encoding="utf-8")
    print(f"Added styling hooks to {count} official source-data panels.")
    return True


def install_css(css_source: Path, css_target: Path) -> bool:
    existing = css_target.read_text(encoding="utf-8")
    if MARKER in existing:
        print("MTEF workspace CSS is already installed; no duplicate was added.")
        return False
    css = css_source.read_text(encoding="utf-8")
    backup(css_target)
    css_target.write_text(existing.rstrip() + "\n\n" + css.strip() + "\n", encoding="utf-8")
    print(f"Appended scoped MTEF styles to {css_target}.")
    return True


def main() -> int:
    root = Path.cwd().resolve()
    if not (root / "manage.py").is_file():
        print("ERROR: Run this installer from the folder containing manage.py.", file=sys.stderr)
        return 2

    css_source = Path(__file__).resolve().parent / "mtef_workspace.css"
    css_target = root / "static" / "css" / "style.css"
    if not css_source.is_file():
        print(f"ERROR: Missing CSS payload: {css_source}", file=sys.stderr)
        return 2
    if not css_target.is_file():
        print(f"ERROR: Could not find the main stylesheet: {css_target}", file=sys.stderr)
        return 2

    review_fallback = root / "mtef" / "templates" / "mtef" / "official_schedule_review.html"
    detail_fallback = root / "mtef" / "templates" / "mtef" / "framework_detail.html"

    try:
        review_template = django_template_path("mtef/official_schedule_review.html", review_fallback)
        detail_template = django_template_path("mtef/framework_detail.html", detail_fallback)
        changes = 0
        changes += int(add_review_class(review_template))
        changes += int(style_source_panels(detail_template))
        changes += int(install_css(css_source, css_target))
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("\nMTEF workspace styling installation complete.")
    print(f"Files changed: {changes}")
    print("Database, migrations, media and approved annual budget records were not changed.")
    print("Next: python manage.py check")
    print("Then restart runserver and hard-refresh the MTEF pages with Ctrl+Shift+R.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
