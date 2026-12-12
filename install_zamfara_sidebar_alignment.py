#!/usr/bin/env python3
"""Install shared sidebar/content alignment CSS safely.

Run from the Django project root (the folder containing manage.py).
This patch modifies only static/css/style.css and the active base.html
stylesheet URL (cache-buster). It does not touch application data,
models, migrations, uploaded media or approved budget records.
"""
from __future__ import annotations

import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

MARKER = "/* ZAMFARA_SHARED_WORKSPACE_ALIGNMENT_END */"
CACHE_TOKEN = "workspace-alignment-20261121"


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(f"{path.name}.pre_sidebar_alignment-{stamp}.bak")
    shutil.copy2(path, target)
    print(f"Backup created: {target}")
    return target


def resolve_active_template(name: str) -> Path:
    try:
        import os
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
        from django.template.loader import get_template
        template = get_template(name)
        origin = getattr(getattr(template, "origin", None), "name", None)
        if origin:
            path = Path(origin).resolve()
            if path.is_file():
                return path
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"Could not resolve active {name}: {exc}") from exc
    raise RuntimeError(f"Django did not resolve an active {name} template.")


def main() -> int:
    root = Path.cwd().resolve()
    if not (root / "manage.py").is_file():
        print("ERROR: Run this script from the directory containing manage.py.", file=sys.stderr)
        return 2

    css_path = root / "static" / "css" / "style.css"
    payload_path = Path(__file__).resolve().parent / "zamfara_sidebar_alignment.css"
    if not css_path.is_file():
        print(f"ERROR: Main stylesheet not found: {css_path}", file=sys.stderr)
        return 2
    if not payload_path.is_file():
        print(f"ERROR: CSS payload missing: {payload_path}", file=sys.stderr)
        return 2

    try:
        base_path = resolve_active_template("base.html")
        print(f"Active base template: {base_path}")
        print(f"Main stylesheet: {css_path}")

        css_text = css_path.read_text(encoding="utf-8")
        if MARKER not in css_text:
            payload = payload_path.read_text(encoding="utf-8").strip()
            backup(css_path)
            css_path.write_text(css_text.rstrip() + "\n\n" + payload + "\n", encoding="utf-8")
            print("Installed shared workspace alignment CSS.")
        else:
            print("Shared workspace alignment CSS is already installed; no duplicate added.")

        base_text = base_path.read_text(encoding="utf-8")
        if CACHE_TOKEN not in base_text:
            pattern = re.compile(r"({%\s*static\s+['\"]css/style\.css['\"]\s*%})(?:\?v=[^'\"\s]+)?")
            updated, count = pattern.subn(rf"\1?v={CACHE_TOKEN}", base_text, count=1)
            if count:
                backup(base_path)
                base_path.write_text(updated, encoding="utf-8")
                print("Updated stylesheet cache-buster in active base template.")
            else:
                print("WARNING: Could not add cache-buster automatically. Clear browser cache after restart.")
        else:
            print("Stylesheet cache-buster already present.")

        # Basic post-install assertions for the layout rules most likely to
        # correct the sidebar overlap.
        final_css = css_path.read_text(encoding="utf-8")
        required = (
            ".app-shell > .main-content",
            "width: calc(100% - 255px) !important;",
            "margin-left: 255px !important;",
            "@media (max-width: 850px)",
            "width: 100% !important;",
        )
        missing = [item for item in required if item not in final_css]
        if missing:
            raise RuntimeError("Post-install CSS validation failed: " + ", ".join(missing))

        print("\nShared sidebar/content alignment installed successfully.")
        print("Desktop: main workspace begins to the right of the 255px sidebar.")
        print("Mobile: sidebar becomes an off-canvas drawer and content uses full width.")
        print("Wide tables remain horizontally scrollable inside the content area.")
        print("No database, migrations, media, source documents or financial records were changed.")
        print("Next: python manage.py check; restart runserver; hard-refresh the affected pages.")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
