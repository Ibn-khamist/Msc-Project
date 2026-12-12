Zamfara MTEF active-template display fix

Purpose:
The earlier patch updated the app-level template. Django may be rendering a different template (for example, a project-level templates/mtef/framework_detail.html), because project-level template directories are searched before app templates. This patch asks Django which template it is actually rendering and inserts the official MTEF financial tables into that exact file.

Apply on Kali:
1. Stop Django with Ctrl+C.
2. Open a terminal in the project folder containing manage.py.
3. Make sure the MTEF virtual environment is active.
4. Extract this ZIP into that project folder.
5. Run:
   python fix_official_mtef_workspace_display.py
6. Run:
   python manage.py check
7. Restart:
   python manage.py runserver
8. Refresh the 2025-2027 MTEF workspace and scroll below Supporting Documents.

The script creates a timestamped backup of the exact active template. It does not modify the database or media files. It checks that the existing view passes official source data to the template before making a change.
