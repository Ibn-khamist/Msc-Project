#!/usr/bin/env python3
"""Style the official EFU-FSP-BPS source-data section on all MTEF detail pages.

Run from the Django project root (the directory containing manage.py).
This is a repeat-safe template/CSS-only update. It creates backups and never
changes the database, migrations, media, or annual budget records.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

START = "<!-- OFFICIAL MTEF SOURCE DATA START -->"
END = "<!-- OFFICIAL MTEF SOURCE DATA END -->"
WRAP_START = "<!-- ZAMFARA_MTEF_SOURCE_DATA_SUITE_START -->"
WRAP_END = "<!-- ZAMFARA_MTEF_SOURCE_DATA_SUITE_END -->"
CSS_MARKER = "/* ZAMFARA_MTEF_SOURCE_DATA_PRESENTATION_V2_END */"


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.name}.pre_source_data_presentation-{stamp}.bak")
    shutil.copy2(path, target)
    print(f"Backup created: {target}")
    return target


def resolve_template() -> Path:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django  # type: ignore
    django.setup()
    from django.template.loader import get_template  # type: ignore

    tpl = get_template("mtef/framework_detail.html")
    origin = getattr(getattr(tpl, "origin", None), "name", None)
    if not origin:
        raise RuntimeError("Django did not provide the active mtef/framework_detail.html path.")
    path = Path(origin).resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Active MTEF detail template not found: {path}")
    return path


def patch_template(path: Path) -> tuple[bool, int]:
    text = path.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise RuntimeError(
            "The official source-data markers were not found in the active template. "
            "No file was changed. Confirm that the official MTEF source-data patch is installed."
        )
    a = text.index(START)
    b = text.index(END, a)
    block = text[a:b + len(END)]

    if WRAP_START in block or WRAP_END in block:
        if not (WRAP_START in block and WRAP_END in block):
            raise RuntimeError("A partial source-data wrapper marker exists; refusing an unsafe edit.")
        wrapped = False
    else:
        # Add the panel class where source sections are still using only .panel.
        block2, added = re.subn(
            r'<section\s+class=(?P<q>[\'\"])panel(?P=q)(?=\s|>)',
            lambda m: f'<section class={m.group("q")}panel mtef-source-data-panel{m.group("q")}',
            block,
        )
        block = block2
        section_count = len(re.findall(r'<section\b[^>]*mtef-source-data-panel', block))
        if section_count < 4:
            raise RuntimeError(
                f"Expected at least four source-data panels; found {section_count}. "
                "No template was changed."
            )
        block = block.replace(
            START,
            START + '\n' + WRAP_START + '\n<div class="mtef-source-data-suite">',
            1,
        )
        block = block.replace(
            END,
            '</div>\n' + WRAP_END + '\n' + END,
            1,
        )
        wrapped = True

    updated = text[:a] + block + text[b + len(END):]
    if updated != text:
        backup(path)
        path.write_text(updated, encoding="utf-8")
        print("Wrapped all official source-data panels in a dedicated presentation container.")
    else:
        print("Source-data template wrapper is already installed.")
    panel_count = len(re.findall(r'<section\b[^>]*mtef-source-data-panel', block))
    return updated != text, panel_count


def main() -> int:
    root = Path.cwd().resolve()
    if not (root / "manage.py").is_file():
        print("ERROR: Run this script from the Django project root containing manage.py.", file=sys.stderr)
        return 2

    css_path = root / "static" / "css" / "style.css"
    if not css_path.is_file():
        print(f"ERROR: Expected main stylesheet not found: {css_path}", file=sys.stderr)
        return 2

    try:
        template_path = resolve_template()
        print(f"Active template: {template_path}")
        template_changed, panel_count = patch_template(template_path)

        css = css_path.read_text(encoding="utf-8")
        css_source = Path(__file__).resolve().parent / "mtef_source_data.css"
        if not css_source.is_file():
            raise FileNotFoundError(f"CSS payload missing: {css_source}")
        if CSS_MARKER in css:
            css_changed = False
            print("Source-data presentation CSS already installed; no duplicate added.")
        else:
            backup(css_path)
            css_path.write_text(
                css.rstrip() + "\n\n" + css_source.read_text(encoding="utf-8").strip() + "\n",
                encoding="utf-8",
            )
            css_changed = True
            print(f"Installed dedicated source-data styles in {css_path}.")

        # Ensure the active base template links to the stylesheet being updated.
        from django.template.loader import get_template  # type: ignore
        base = get_template("base.html")
        base_origin = getattr(getattr(base, "origin", None), "name", None)
        if base_origin:
            base_text = Path(base_origin).read_text(encoding="utf-8")
            if "css/style.css" not in base_text:
                print(
                    "WARNING: The active base.html does not appear to link css/style.css. "
                    "The source-data container was patched, but verify the stylesheet link."
                )

        print("\nOfficial MTEF source-data styling update completed.")
        print(f"Source-data panels detected: {panel_count}")
        print(f"Template changed: {template_changed}")
        print(f"Stylesheet changed: {css_changed}")
        print("No database, migration, media, approved budget or source financial values were changed.")
        print("Next: python manage.py check; restart runserver; hard-refresh both MTEF detail pages.")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
