# Public MTEF Documents Patch

## What this fixes

The public portal's previous section counted only PDF attachments. The supplied official MTEF source materials are Word and Excel files, so they were not included in the `MTEF PDF Documents` list and the page showed `0 documents` even though those source files were registered in the MTEF source manifest.

This patch changes the public budget portal to list the official EFU-FSP-BPS source workbook and supporting report for each registered MTEF period, across PDF, DOCX, XLSX and other common document formats. It also discovers additional file-backed MTEF document records where the project has such a model.

The source documents are exposed as public reference material with the actual framework status (Draft/Approved) shown on each card. The patch does **not** approve either framework, publish the annual budget dataset, alter financial figures, or change review flags.

## Install

1. Stop the Django server with `Ctrl+C`.
2. Open a terminal in the project directory (the folder containing `manage.py`).
3. Extract the ZIP into that directory.
4. Run:

```bash
python install_public_mtef_documents.py
python manage.py check
python manage.py runserver
```

No database migration is required.

## Verify the MTEF files were found

Run:

```bash
python manage.py shell -c 'from mtef.public_mtef_documents import get_public_mtef_documents; docs=get_public_mtef_documents(); print("Public MTEF documents:", len(docs)); [print(d["period"], "|", d["title"], "|", d["filename"], "|", d["parent_status"]) for d in docs]'
```

The standard installation should find the official source workbook and supporting report for each registered period (2025–2027 and 2026–2028), provided those files are still present under `MEDIA_ROOT`.

If the result is zero, use this read-only command to see the exact source filenames and their matching media files:

```bash
python manage.py shell -c 'from pathlib import Path; from django.conf import settings; from mtef.models import MTEFFramework; root=Path(settings.MEDIA_ROOT); print("MEDIA_ROOT:",root); [print(f.start_year, f.end_year, (f.official_source_data or {}).get("source_document"), (f.official_source_data or {}).get("source_workbook")) for f in MTEFFramework.objects.all()]; print("Files:", [p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()])'
```

That diagnostic is only needed if the four original source files are missing from `MEDIA_ROOT`.

## Public pages

- Public Budget Portal: `/governance/public/`
- Public MTEF Source Library: `/mtef/public/`

PDFs have a View PDF action and a Download action. Word and Excel source materials have a Download action. Source files are served through a controlled Django view based on the filenames in `MTEFFramework.official_source_data`, so the link does not depend on the development server's generic `/media/` route.

## Safety

- Does not modify SQLite data or migrations.
- Does not change MTEF framework status.
- Does not change FY2025/FY2026 publication status.
- Does not write to approved annual-budget financial records.
- Backs up each modified Python/template file before changing it.
- Only exposes the two allow-listed official source keys (`source_workbook`, `source_document`) for the registered MTEF periods, plus document records explicitly marked public when a file-backed document model exists.
