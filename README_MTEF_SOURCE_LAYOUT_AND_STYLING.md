# MTEF source-data and document-area layout/style fix

This is a template/CSS-only fix for the MTEF framework detail pages.

## Why this is needed

The detail template closes the dashboard `main-content` and `app-shell` containers before rendering the macroeconomic assumptions, supporting-document actions and official source-data schedules. Those lower sections therefore fall outside the dashboard content layout. Styling only the source panel is not enough; the container structure must also be corrected.

## Installation (Kali Linux)

Run from the project root (the folder containing `manage.py`):

```bash
unzip -o "$HOME/Downloads/Zamfara_MTEF_Source_Layout_And_Style_Fix.zip" -d .
python fix_mtef_source_section_layout.py
python manage.py check
python manage.py runserver
```

Then hard-refresh both pages (`Ctrl+Shift+R`):

- `http://127.0.0.1:8000/mtef/framework/2/`
- `http://127.0.0.1:8000/mtef/framework/3/`

## What it changes

- Moves the existing `</main></div>` closing tags below the macro assumptions, publication-document controls and official source-data schedules, so these sections remain inside the sidebar/main-content workspace.
- Applies consistent styling to the source-data panels, their wide tables, accordions and review warnings.
- Styles the document-publication action buttons, including form-based **Make public** buttons.
- Adds a stylesheet cache-buster to the active `base.html` so the browser fetches the latest CSS.
- Resolves the actual active Django templates before editing.
- Makes backups of the exact files it changes and is safe to run again.

No database, migration, media, uploaded document, budget record or source figure is modified. No migration is required.
