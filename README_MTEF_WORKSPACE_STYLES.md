# Zamfara MTEF Workspace Styling Patch

This patch styles the new **Official MTEF Financial Mapping & Review** page and the official source-data panels on each MTEF framework detail page.

## What it changes

- Adds a scoped page class to `mtef/official_schedule_review.html` (the actual active template is resolved through Django where possible).
- Adds scoped class names to the official source-data sections of `mtef/framework_detail.html`.
- Appends responsive styles to `static/css/style.css` for the new review page, KPI cards, forms, buttons, tables, review flags, expandable schedules and source-data panels.
- Uses the existing application's colours, sidebar and base layout.

## What it does not change

- No database changes or migrations.
- No changes to approved annual budget records.
- No changes to MTEF source figures, mappings, review decisions or framework statuses.
- No changes to uploaded documents or the `media` directory.

## Installation on Kali Linux

Run from the project folder containing `manage.py`, with the project's virtual environment active:

```bash
cd "$HOME/Desktop/My Project file/MTEF"
unzip -o "$HOME/Downloads/Zamfara_MTEF_Workspace_Styles_Patch.zip" -d .
python install_mtef_workspace_styles.py
python manage.py check
```

Restart the development server:

```bash
python manage.py runserver
```

Hard-refresh the browser with `Ctrl+Shift+R`.

## Safety and repeatability

The installer creates timestamped `.bak` copies of each file before changing it. It is idempotent: running it again will not append duplicate CSS or duplicate page classes. The CSS is scoped to the MTEF review page and source-data panels so it does not redesign unrelated dashboard screens.
