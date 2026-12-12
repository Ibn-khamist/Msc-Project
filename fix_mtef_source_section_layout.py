#!/usr/bin/env python3
"""Keep MTEF assumptions, publication documents and official source schedules
inside the shared dashboard main-content layout and apply consistent styling.

Run from the Django project root (the directory containing manage.py).
This is a repeat-safe HTML/CSS-only patch. It backs up every file it changes
and does not modify models, migrations, database, media or financial records.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

MACRO_START = "<!-- STEP 250 MACROECONOMIC ASSUMPTIONS START -->"
SOURCE_START = "<!-- OFFICIAL MTEF SOURCE DATA START -->"
SOURCE_END = "<!-- OFFICIAL MTEF SOURCE DATA END -->"
CSS_MARKER = "/* ZAMFARA_MTEF_SOURCE_LAYOUT_AND_DOCUMENT_STYLES_END */"
CACHE_TOKEN = "mtef-detail-layout-20261121"


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.name}.pre_mtef_source_layout-{stamp}.bak")
    shutil.copy2(path, target)
    print(f"Backup created: {target}")
    return target


def resolve_template(template_name: str) -> Path:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    import django  # type: ignore
    django.setup()
    from django.template.loader import get_template  # type: ignore

    template = get_template(template_name)
    origin = getattr(getattr(template, "origin", None), "name", None)
    if not origin:
        raise RuntimeError(f"Django could not resolve the active {template_name} template.")
    path = Path(origin).resolve()
    if not path.is_file():
        raise FileNotFoundError(path)
    return path


def move_main_content_closing(template: str) -> tuple[str, bool]:
    macro_at = template.find(MACRO_START)
    source_start_at = template.find(SOURCE_START)
    source_end_at = template.find(SOURCE_END)
    if min(macro_at, source_start_at, source_end_at) < 0 or source_end_at < source_start_at:
        raise RuntimeError(
            "The expected MTEF macro/source-data markers were not found. "
            "No template was changed; this patch is intended for the updated MTEF workspace template."
        )

    # The original detail template closes </main></div> immediately after the
    # framework information panels, leaving all later MTEF tables/documents
    # outside the sidebar/main-content layout. Move that close to the end.
    candidates = list(re.finditer(r"</main>\s*</div>", template[:macro_at], flags=re.I))
    closing_pairs_after_source = list(re.finditer(r"</main>\s*</div>", template[source_end_at + len(SOURCE_END):], flags=re.I))

    if closing_pairs_after_source:
        return template, False  # already correctly enclosed
    if not candidates:
        # Do not guess if the active template does not have the expected shell.
        raise RuntimeError(
            "Could not find the app-shell closing tags before the MTEF financial sections. "
            "No template was changed."
        )

    closing = candidates[-1]
    # Remove only the final main/app-shell close before the macro section.
    updated = template[:closing.start()] + template[closing.end():]

    # Append the close after the END marker's surrounding Django conditional.
    end_at = updated.find(SOURCE_END)
    suffix_start = end_at + len(SOURCE_END)
    endif = re.search(r"{%\s*endif\s*%}", updated[suffix_start:])
    if not endif:
        raise RuntimeError("Could not find the closing Django conditional after the source-data section.")
    insert_at = suffix_start + endif.end()
    updated = updated[:insert_at] + "\n\n    </main>\n</div>\n" + updated[insert_at:]

    # Sanity check: the final shell close must now be after the source data.
    final_source_end = updated.find(SOURCE_END)
    final_close = updated.rfind("</main>")
    if final_close < final_source_end:
        raise RuntimeError("Layout verification failed: main-content still closes before source data.")
    return updated, True


def append_stylesheet(css_path: Path, css_payload: Path) -> bool:
    if not css_payload.is_file():
        raise FileNotFoundError(f"Missing CSS payload: {css_payload}")
    css = css_path.read_text(encoding="utf-8")
    if CSS_MARKER in css:
        print("MTEF source/layout CSS already installed; no duplicate added.")
        return False
    backup(css_path)
    payload = css_payload.read_text(encoding="utf-8").strip()
    css_path.write_text(css.rstrip() + "\n\n" + payload + "\n", encoding="utf-8")
    print(f"Installed MTEF source/layout CSS in {css_path}.")
    return True


def add_cache_buster(base_path: Path) -> bool:
    text = base_path.read_text(encoding="utf-8")
    if CACHE_TOKEN in text:
        print("Stylesheet cache-buster already present.")
        return False
    # Keep the Django static template tag intact and put the version query
    # immediately after it inside the href value.
    candidates = (
        "{% static 'css/style.css' %}",
        '{% static "css/style.css" %}',
    )
    updated = text
    for static_tag in candidates:
        if static_tag in updated:
            updated = updated.replace(static_tag, static_tag + f"?v={CACHE_TOKEN}", 1)
            break
    if updated == text:
        print("WARNING: Could not automatically add a CSS cache-buster to base.html.")
        return False
    backup(base_path)
    base_path.write_text(updated, encoding="utf-8")
    print("Added a stylesheet cache-buster to the active base template.")
    return True


def main() -> int:
    root = Path.cwd().resolve()
    if not (root / "manage.py").is_file():
        print("ERROR: Run this installer from the directory containing manage.py.", file=sys.stderr)
        return 2

    css_path = root / "static" / "css" / "style.css"
    css_payload = Path(__file__).resolve().parent / "mtef_source_layout.css"
    if not css_path.is_file():
        print(f"ERROR: Main stylesheet not found: {css_path}", file=sys.stderr)
        return 2

    try:
        template_path = resolve_template("mtef/framework_detail.html")
        base_path = resolve_template("base.html")
        print(f"Active MTEF detail template: {template_path}")
        print(f"Active base template: {base_path}")

        original = template_path.read_text(encoding="utf-8")
        updated, template_changed = move_main_content_closing(original)
        if template_changed:
            backup(template_path)
            template_path.write_text(updated, encoding="utf-8")
            print("Moved the main-content/app-shell closing tags below the financial schedules and source-data section.")
        else:
            print("MTEF schedules are already inside the main-content/app-shell container.")

        css_changed = append_stylesheet(css_path, css_payload)
        cache_changed = add_cache_buster(base_path)

        # Verify template structural relationship and marker presence.
        final_text = template_path.read_text(encoding="utf-8")
        end_marker_at = final_text.find(SOURCE_END)
        main_close_at = final_text.rfind("</main>")
        if end_marker_at < 0 or main_close_at < end_marker_at:
            raise RuntimeError("Post-install verification failed: source panels are not inside main-content.")

        print("\nMTEF source-data layout/styling update completed.")
        print(f"Template layout changed: {template_changed}")
        print(f"Stylesheet changed: {css_changed}")
        print(f"Cache-buster changed: {cache_changed}")
        print("No database, migration, media, approved budget or financial source values were changed.")
        print("Next: python manage.py check; restart runserver; hard-refresh both MTEF detail pages.")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
