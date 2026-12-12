# Zamfara State MTEF and Budget Portal — Update Guide

## What this update adds

1. **Browser-based annual budget upload** for administrators and data officers.
2. **Staging and validation preview** before financial records are written.
3. **Independent approval**: the person who uploads a batch cannot approve that same batch.
4. **Controlled import**: only an approved batch can be imported. The existing approved-budget dataset for a fiscal year is protected from accidental second imports.
5. **MTEF document repository** attached to individual three-year planning periods.
6. **Budget publication document repository** supporting multiple PDF documents per fiscal year, including approved and revised budget publications.
7. **Public portal navigation** for approved budgets and MTEF documents, with PDF viewing and download links.
8. Existing dashboard calculations, financial records, import batches, publication controls and audit logs are retained.

## Important compatibility limit

The browser-based annual budget importer currently supports `.xlsx` files that follow the same worksheet names and column layout as the supplied FY2026 approved-budget workbook. It is suitable for later fiscal years when the official workbook uses that same structure. A workbook with a different layout is rejected rather than guessed or imported incorrectly.

The MTEF Excel and Word files are registered as source documents in the MTEF repository. This update does **not** automatically translate every cell in those EFU-FSP-BPS workbooks into numerical MTEF database projections. MTEF assumptions, revenue projections and expenditure ceilings remain managed through the existing MTEF data-entry forms until a separate, worksheet-by-worksheet extraction mapping is approved.

The FY2025 approved-budget records already in the database are preserved. A second annual approved-budget dataset cannot be appended to FY2025 or FY2026 through the new upload workflow. A revised-budget financial-data replacement workflow requires its own explicit review rules; the supplied revised PDF can be stored as a publication document without changing financial records.

## Before updating an existing installation

1. Stop the Django development server.
2. Make a backup copy of `db.sqlite3`.
3. Make a backup copy of the entire `media` folder.
4. Keep the current database and media folder when replacing application code. Do not overwrite a newer working database with an older database from an archive.
5. Extract the updated project files into the project directory.
6. The ZIP intentionally excludes `.env` so that an old secret is not redistributed. Copy `.env.example` to `.env`, generate a new secret key with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`, and place that value in `DJANGO_SECRET_KEY`. The example is configured for local-only development (`DEBUG=True`, localhost allowed, SSL redirect disabled).

## Apply the database migrations

Open a terminal in the folder containing `manage.py`. If a virtual environment has not yet been created, use:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

On Windows PowerShell, activate it with `.venv\Scripts\Activate.ps1` instead. Then run:

```bash
python manage.py migrate
python manage.py check
```

The migrations add the fiscal-year reference to import batches, MTEF documents and budget publication documents. They do not delete existing financial records.

## Register the supplied documents

After migrations, run this command once using the username of an active system administrator:

```bash
python manage.py register_source_documents --actor YOUR_ADMIN_USERNAME
```

The command is safe to rerun: it checks for existing framework/document entries before adding them.

It registers:

- MTEF periods **2025–2027** and **2026–2028** as drafts, without changing the existing **2027–2029** framework.
- The supplied EFU-FSP-BPS Excel and Word files against their relevant MTEF periods.
- The two supplied FY2025 budget PDFs against a draft FY2025 publication, if FY2025 approved-budget records exist.
- The supplied FY2026 approved-budget PDF against the existing published FY2026 dataset.

FY2025 publication documents remain private until the normal publication approval process is completed and an administrator marks the documents public. MTEF documents also remain private until the planning period is approved and an administrator marks the document public.

## Upload a new annual budget

1. Sign in as a user with the **ADMIN** or **DATA_OFFICER** role.
2. Open **Data Imports** or click **Upload New Budget** in the sidebar/dashboard.
3. Enter a descriptive title and fiscal year.
4. Select the annual approved-budget `.xlsx` workbook from the computer.
5. Click **Upload and inspect workbook**.
6. Open the generated import batch and review the source-row counts, valid rows, invalid rows, duplicate rows, zero-value rows and blank rows.
7. If the batch contains invalid or duplicate rows, correct the source workbook and upload a corrected copy. The system will not permit approval while those validation problems remain.
8. A different user with the **APPROVER** role must open the batch and click **Approve Budget Batch**.
9. An administrator or data officer can then click **Import Approved Budget**.
10. After a successful import, the records become available to the dashboard, analytics and reports for that fiscal year.

Uploading and staging do not change dashboard totals. The financial database changes only after approval and successful import.

## Upload approved-budget PDFs

1. Open **Publications** and select the relevant fiscal-year publication.
2. In **Budget Publication Documents**, enter a document title, choose the document type and select the PDF file.
3. Upload the document. It is private by default for non-administrator users.
4. An administrator can make a document public only after the parent publication is in **PUBLISHED** status.
5. Public users can open the publication and view or download each public PDF. The existing CSV dataset download remains available.

## Manage MTEF documents

1. Open **MTEF Planning** and select the relevant planning period.
2. Use **Upload document** to attach an EFU-FSP-BPS workbook, PDF or Word document.
3. Documents are private by default. An administrator may make a document public only after its MTEF framework is approved.
4. Public documents appear in **Public MTEF Documents**.

## Data-protection rules

- Do not delete or replace `db.sqlite3` during an update.
- Do not delete the `media` folder; it contains uploaded source files and publication documents.
- Do not manually edit approved financial records to force dashboard totals to match a workbook.
- Do not upload a revised annual budget as a second approved dataset for a year that already has approved records. The importer intentionally blocks that operation to prevent double-counting.
- Keep a separate backup before any future database migration or bulk import.

## Verification performed for this update

- Django system check: passed with no issues.
- Migration consistency check: no model changes missing from migrations.
- All 14 changed templates compiled successfully.
- 63 automated tests passed when run in four groups (23 tests, 16 tests, 10 tests and 14 tests).
- The supplied FY2026 workbook was processed in a non-writing validation run: 28,000 source rows, 2,837 valid, 0 invalid, 0 duplicate, 24,163 zero-value and 1,000 blank rows.
- A full staging → independent approval → import test was completed against a temporary copy of the database. It imported 2,851 financial records for a test FY2027 without changing the supplied database.
- The supplied database file was not modified during development and validation.

The actual client computer should still run `migrate` and `check` after the updated files are installed. The production database must not be used for test imports.
