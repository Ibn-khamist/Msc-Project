# MTEF Framework Detail Page Styling Correction

This small corrective patch fixes a scoping issue in the earlier MTEF styling update. The CSS was scoped under `.mtef-official-review`, but the shared `mtef/framework_detail.html` page did not wrap its entire content in that class. As a result, the source schedules and supporting sections on framework detail pages could remain unstyled.

The installer resolves the active Django template, wraps the complete content block in the style scope, and ensures the scoped stylesheet is installed. Since framework IDs 2 and 3 use the same detail template, the correction applies to both planning periods and any future framework pages.

## Install on Kali Linux

From the project folder containing `manage.py`:

```bash
unzip -o "$HOME/Downloads/Zamfara_MTEF_Framework_Detail_Style_Fix.zip" -d .
python install_mtef_detail_styles.py
python manage.py check
python manage.py runserver
```

Hard-refresh both pages with `Ctrl+Shift+R`:

- `http://127.0.0.1:8000/mtef/framework/2/`
- `http://127.0.0.1:8000/mtef/framework/3/`

## Safety

The installer backs up the active template and stylesheet before changing them. It is safe to run again. It does not change the database, migrations, media files, approved annual budget records, or MTEF figures.
