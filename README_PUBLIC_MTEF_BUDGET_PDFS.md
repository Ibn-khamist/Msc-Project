# Public MTEF and Budget PDF Catalogue

This incremental patch adds a styled **MTEF and Official Budget PDF Documents** section to the existing Public Budget Datasets page (`/governance/public/`). It automatically discovers PDF attachments from registered MTEF framework-document models and registered annual budget publication-document models.

## What it does

- Lists only `.pdf` files attached to registered MTEF documents associated with the 2025–2027, 2026–2028, or 2027–2029 frameworks.
- Lists only `.pdf` files attached to registered FY2025/FY2026 budget publication-document records.
- Shows the document title, filename, period/year, document type, and parent framework/publication status.
- Provides separate **View PDF** and **Download PDF** actions. The download endpoint resolves a document record by category and primary key; it never accepts a filesystem path from the URL.
- Respects explicit `is_public`/`public`/`publicly_available` Boolean flags or `visibility`/`access_level` fields. A document with an explicit non-public flag is not listed or downloadable.
- Does not publish a draft MTEF framework, change an annual dataset's status, or change financial data.
- Leaves source-data review warnings visible through the existing Public MTEF Source Library.

The current registered EFU-FSP-BPS source attachments are Excel and Word documents. They remain available through the **Public MTEF Source Library**. This patch does not silently convert a spreadsheet or Word document into a PDF. If no actual PDF has been attached to an MTEF framework, the public page explains that clearly. The registered FY2025/FY2026 budget source PDFs appear in their own subsection.

## Install on Kali Linux

Stop the Django server with `Ctrl+C`, then from the directory containing `manage.py`:

```bash
cd "$HOME/Desktop/My Project file/MTEF"
unzip -o "$HOME/Downloads/Zamfara_Public_MTEF_Budget_PDFs_Patch.zip" -d .
python install_public_pdf_catalog.py
python manage.py check
python manage.py runserver
```

Open:

`http://127.0.0.1:8000/governance/public/`

Hard-refresh with `Ctrl+Shift+R`.

## Notes

- No migration is required.
- The installer backs up every existing Python, URL, and template file it modifies.
- The patch does not alter `db.sqlite3`, the `media` folder, approved budget records, MTEF figures, or publication/framework statuses.
- Ensure the existing `publish_official_source_material --apply --actor Administrator` process has been run if the document models have explicit visibility flags. Documents whose visibility remains private are intentionally not exposed.
