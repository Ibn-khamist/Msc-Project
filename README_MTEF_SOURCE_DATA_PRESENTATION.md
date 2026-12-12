# Zamfara MTEF Official Source Data Styling Patch

This patch styles the **Official EFU-FSP-BPS Source Data** section on the shared MTEF framework detail page. It is designed to work for both the 2025–2027 and 2026–2028 periods and later planning periods.

## What it changes

- Wraps the five official source-data sections in a dedicated presentation container.
- Styles the macroeconomic source table, aggregate fiscal framework accordions, sector schedules, reconciliation table, and quality-review list.
- Gives the source-data tables horizontal scrolling and sticky headers on smaller screens.
- Uses standalone selectors, so source panels remain styled even if the legacy template places them outside the original sidebar/main-content wrapper.

## Install on Kali Linux

From the project directory containing `manage.py`:

```bash
unzip -o "$HOME/Downloads/Zamfara_MTEF_Source_Data_Presentation_Patch.zip" -d .
python install_mtef_source_data_presentation.py
python manage.py check
python manage.py runserver
```

Then open both MTEF workspaces and hard-refresh with `Ctrl+Shift+R`:

- http://127.0.0.1:8000/mtef/framework/2/
- http://127.0.0.1:8000/mtef/framework/3/

Scroll to **Official EFU-FSP-BPS Source Data**.

## Safety

The installer resolves the active Django template, backs up the active template and `static/css/style.css`, then adds the wrapper and CSS. It is safe to run more than once. It does not change the database, migrations, media, source values, approved annual budget records, or MTEF financial records.
