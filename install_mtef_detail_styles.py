#!/usr/bin/env python3
"""Apply the missing page-level style scope to all MTEF framework detail pages.

Run from the Django project root (the directory containing manage.py).
This is an idempotent, non-database update. It backs up every file it changes.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT_START = "<!-- ZAMFARA_MTEF_DETAIL_STYLE_SCOPE_START -->"
ROOT_END = "<!-- ZAMFARA_MTEF_DETAIL_STYLE_SCOPE_END -->"
CSS_END = "/* ZAMFARA_MTEF_WORKSPACE_STYLES_END */"


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.name}.pre_mtef_detail_styles-{stamp}.bak")
    shutil.copy2(path, target)
    print(f"Backup created: {target}")
    return target


def active_template_path() -> Path:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django  # type: ignore
    django.setup()
    from django.template.loader import get_template  # type: ignore

    template = get_template("mtef/framework_detail.html")
    origin = getattr(getattr(template, "origin", None), "name", None)
    if not origin:
        raise RuntimeError("Django did not report the active framework detail template path.")
    path = Path(origin).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Active template does not exist: {path}")
    return path


def add_page_scope(template_path: Path) -> bool:
    content = template_path.read_text(encoding="utf-8")
    if ROOT_START in content and ROOT_END in content:
        print("Framework detail page already has the full-page MTEF style scope.")
        return False
    if ROOT_START in content or ROOT_END in content:
        raise RuntimeError("Only one page-scope marker exists; refusing to alter a partially patched template.")

    block_match = re.search(r"{%\s*block\s+content\s*%}", content)
    end_matches = list(re.finditer(r"{%\s*endblock(?:\s+content)?\s*%}", content))
    if not block_match or not end_matches:
        raise RuntimeError("Could not safely locate the content block boundaries in the active template.")
    end_match = end_matches[-1]
    if end_match.start() <= block_match.end():
        raise RuntimeError("The final endblock does not follow the content block; refusing to patch.")

    opening = (
        "\n" + ROOT_START + "\n"
        + '<div class="mtef-official-review mtef-framework-detail">\n'
    )
    closing = "\n</div>\n" + ROOT_END + "\n"
    updated = content[:block_match.end()] + opening + content[block_match.end():end_match.start()] + closing + content[end_match.start():]
    backup(template_path)
    template_path.write_text(updated, encoding="utf-8")
    print("Wrapped the complete framework detail content in the MTEF styling scope.")
    print("This shared template applies to every planning period, including /mtef/framework/2/ and /mtef/framework/3/.")
    return True


def ensure_css(css_source: Path, css_target: Path) -> bool:
    if not css_target.is_file():
        raise FileNotFoundError(f"Main stylesheet not found: {css_target}")
    existing = css_target.read_text(encoding="utf-8")
    if CSS_END in existing:
        print("MTEF workspace CSS is already present; no duplicate stylesheet was added.")
        return False
    css = css_source.read_text(encoding="utf-8")
    backup(css_target)
    css_target.write_text(existing.rstrip() + "\n\n" + css.strip() + "\n", encoding="utf-8")
    print(f"Installed the MTEF workspace CSS in {css_target}.")
    return True


def main() -> int:
    root = Path.cwd().resolve()
    if not (root / "manage.py").is_file():
        print("ERROR: Run this script from the directory containing manage.py.", file=sys.stderr)
        return 2
    css_source = Path(__file__).resolve().parent / "mtef_workspace.css"
    if not css_source.is_file():
        print(f"ERROR: CSS payload missing: {css_source}", file=sys.stderr)
        return 2

    try:
        template_path = active_template_path()
        print(f"Active MTEF detail template: {template_path}")
        template_changed = add_page_scope(template_path)
        css_changed = ensure_css(css_source, root / "static" / "css" / "style.css")
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print("\nMTEF framework detail styling correction complete.")
    print(f"Template changed: {template_changed}")
    print(f"Stylesheet changed: {css_changed}")
    print("Database, migrations, media and approved annual budget records were not changed.")
    print("Next: python manage.py check; restart runserver; hard-refresh /mtef/framework/2/ and /mtef/framework/3/.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
