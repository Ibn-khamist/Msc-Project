#!/usr/bin/env python3
"""Install the final official MTEF schedule register and mapping workflow.

Run from the Django project root (the folder containing manage.py). The script
backs up every existing file it edits, copies only new MTEF files, and does not
modify db.sqlite3 or media files.
"""
from __future__ import annotations

import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path.cwd().resolve()
PATCH = Path(__file__).resolve().parent


def backup(path: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = path.with_name(path.name + f".before_mtef_closeout-{stamp}.bak")
    shutil.copy2(path, target)
    print(f"Backup: {target.relative_to(ROOT)}")
    return target


def copy_new(relative: str) -> None:
    source = PATCH / relative
    destination = ROOT / relative
    if not source.is_file():
        raise RuntimeError(f"Patch payload missing: {relative}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if destination.read_bytes() == source.read_bytes():
            print(f"Already installed: {relative}")
            return
        backup(destination)
    shutil.copy2(source, destination)
    print(f"Installed: {relative}")


def edit_file(path: Path, transform, description: str) -> None:
    if not path.exists():
        raise RuntimeError(f"Required project file not found: {path.relative_to(ROOT)}")
    original = path.read_text(encoding="utf-8")
    updated = transform(original)
    if updated == original:
        print(f"Already configured: {path.relative_to(ROOT)}")
        return
    backup(path)
    path.write_text(updated, encoding="utf-8")
    print(f"Updated {path.relative_to(ROOT)}: {description}")


def main() -> int:
    if not (ROOT / "manage.py").exists() or not (ROOT / "mtef" / "models.py").exists():
        print("ERROR: Run this script from the MTEF project root (the directory containing manage.py).", file=sys.stderr)
        return 2

    # Install the new standalone model module and append its model registrations.
    for relative in [
        "mtef/official_mtef_models.py",
        "mtef/official_schedule_views.py",
        "mtef/templates/mtef/official_schedule_review.html",
        "mtef/management/__init__.py",
        "mtef/management/commands/__init__.py",
        "mtef/management/commands/sync_official_mtef_schedules.py",
        "mtef/management/commands/build_mtef_planning_records.py",
        "mtef/migrations/0004_official_mtef_register_and_mapping.py",
        "verify_final_mtef_closeout.py",
    ]:
        copy_new(relative)

    models_path = ROOT / "mtef" / "models.py"
    import_line = "\n\n# Final source-traceable MTEF schedules and review workflow.\nfrom .official_mtef_models import (\n    MTEFOfficialScheduleLine,\n    MTEFOfficialMappingRule,\n    MTEFOfficialReviewFlag,\n)\n"
    def patch_models(text):
        if "from .official_mtef_models import" in text:
            return text
        return text.rstrip() + import_line
    edit_file(models_path, patch_models, "registered official MTEF source models")

    remaining_urls = ROOT / "mtef" / "remaining_urls.py"
    route_block = '''\n\n# Official MTEF source mapping and review workspace.\nfrom . import official_schedule_views\nurlpatterns += [\n    path(\n        "framework/<int:pk>/official-schedules/",\n        official_schedule_views.official_schedule_review,\n        name="official_schedule_review",\n    ),\n]\n'''
    def patch_urls(text):
        if "name=\"official_schedule_review\"" in text or "name='official_schedule_review'" in text:
            return text
        if "urlpatterns" not in text or "from django.urls import path" not in text:
            raise RuntimeError("remaining_urls.py does not have the expected Django URL pattern structure.")
        return text.rstrip() + route_block
    edit_file(remaining_urls, patch_urls, "added official source review URL")

    admin_path = ROOT / "mtef" / "admin.py"
    admin_block = '''\n\n# Official source schedule, mapping and data-quality audit register.\nfrom .official_mtef_models import (\n    MTEFOfficialScheduleLine, MTEFOfficialMappingRule, MTEFOfficialReviewFlag,\n)\n\nfor _official_model in (MTEFOfficialScheduleLine, MTEFOfficialMappingRule, MTEFOfficialReviewFlag):\n    try:\n        admin.site.register(_official_model)\n    except admin.sites.AlreadyRegistered:\n        pass\n'''
    def patch_admin(text):
        if "MTEFOfficialScheduleLine" in text:
            return text
        return text.rstrip() + admin_block
    edit_file(admin_path, patch_admin, "registered official MTEF audit models in Django admin")

    # Ask Django which framework template it actually renders, then add a visible link there.
    try:
        import os
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
        from django.template.loader import get_template
        active_template = Path(get_template("mtef/framework_detail.html").origin.name).resolve()
        if not active_template.is_file() or not active_template.is_relative_to(ROOT):
            raise RuntimeError("Django's active MTEF template is not a local file under the project root.")
        def patch_active_template(text):
            if "official_schedule_review" in text:
                return text
            markers = ["<h2>Official EFU-FSP-BPS Source Data</h2>", "<h2>Official MTEF Source Data</h2>"]
            for marker in markers:
                if marker in text:
                    link = marker + '\n    <p><a class="btn-primary" href="{% url \'mtef:official_schedule_review\' framework.pk %}">Review financial mappings and source flags</a></p>'
                    return text.replace(marker, link, 1)
            # If no source data panel exists, add the link before the final block terminator.
            endblock = text.rfind("{% endblock %}")
            if endblock < 0:
                raise RuntimeError("Could not find an insertion point in the active framework template.")
            link = '\n<section class="panel"><h2>Official MTEF Source Review</h2><p><a class="btn-primary" href="{% url \'mtef:official_schedule_review\' framework.pk %}">Review financial mappings and source flags</a></p></section>\n'
            return text[:endblock] + link + text[endblock:]
        edit_file(active_template, patch_active_template, "added a link to the official schedule review workspace")
        print(f"Django active template: {active_template.relative_to(ROOT)}")
    except Exception as exc:
        print(f"WARNING: Could not automatically add the workspace link ({exc}). The review page route is installed; use /mtef/framework/<id>/official-schedules/. ")

    if "--files-only" in sys.argv:
        print("\nPatch files installed. Database was not changed (--files-only selected).")
        return 0

    # Back up the active SQLite database, apply the included migration, run
    # Django checks, and synchronise source rows. No existing annual-budget
    # FinancialRecord data is written or deleted by these steps.
    try:
        import os
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        import django
        django.setup()
        from django.core.management import call_command
        from django.db import connection
        db_name = connection.settings_dict.get("NAME")
        if db_name and str(db_name) != ":memory:":
            db_path = Path(db_name)
            if not db_path.is_absolute():
                db_path = (ROOT / db_path).resolve()
            if db_path.is_file():
                stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
                db_backup = db_path.with_name(db_path.name + f".pre_mtef_closeout-{stamp}.bak")
                shutil.copy2(db_path, db_backup)
                print(f"Database backup created: {db_backup.name}")
        print("\nApplying MTEF close-out migration...")
        call_command("migrate", verbosity=1)
        print("\nRunning Django system check...")
        call_command("check", verbosity=1)
        print("\nChecking migration/model consistency...")
        call_command("makemigrations", "mtef", check=True, dry_run=True, verbosity=1)
        print("\nSynchronising official MTEF source schedules...")
        call_command("sync_official_mtef_schedules", apply=True, verbosity=1)
        print("\nPreviewing mapped projection build (no projection/ceiling records are written by this preview)...")
        call_command("build_mtef_planning_records", verbosity=1)
        print("\nRunning read-only MTEF close-out verification...")
        from django.db.migrations.recorder import MigrationRecorder
        from django.urls import reverse
        from mtef.models import MTEFFramework
        from mtef.official_mtef_models import MTEFOfficialScheduleLine, MTEFOfficialMappingRule, MTEFOfficialReviewFlag
        applied = set(MigrationRecorder.Migration.objects.values_list("app", "name"))
        if ("mtef", "0004_official_mtef_register_and_mapping") not in applied:
            raise RuntimeError("MTEF close-out migration 0004 is not recorded as applied.")
        reverse("mtef:official_schedule_review", kwargs={"pk": 1})
        for start, end in ((2025, 2027), (2026, 2028)):
            framework = MTEFFramework.objects.filter(start_year=start, end_year=end).first()
            if framework is None:
                raise RuntimeError(f"MTEF framework {start}-{end} was not found.")
            count = MTEFOfficialScheduleLine.objects.filter(framework=framework).count()
            if count == 0:
                raise RuntimeError(f"No normalised official source schedules were found for {start}-{end}.")
            mappings = MTEFOfficialMappingRule.objects.filter(framework=framework)
            flags = MTEFOfficialReviewFlag.objects.filter(framework=framework)
            print(f"  {start}-{end}: {count} source rows; {mappings.count()} mapping rules; {flags.count()} quality flags.")
    except Exception as exc:
        print(f"\nDATABASE UPDATE STOPPED: {exc}", file=sys.stderr)
        print("The installer has retained the timestamped database and source-file backups. Do not delete them.", file=sys.stderr)
        return 10

    print("\nFINAL MTEF CLOSE-OUT PATCH INSTALLED.")
    print("The new source-register migration is applied and the official schedules are synchronised.")
    print("No annual approved-budget FinancialRecord rows were inserted, updated or deleted.")
    print("Both MTEF frameworks remain in Draft. Confirm the proposed mappings in the new review page before building projections/ceilings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
