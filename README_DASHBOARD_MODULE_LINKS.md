# Zamfara Dashboard Module Directory Patch

## Purpose
Adds a grouped, role-aware system navigation directory directly to the main dashboard so an administrator can open the application modules from one page.

## Dashboard links included
- Budget and data management: MDA Budget Overview, Data Imports, Upload New Budget, Financial Records, MDA Directory, Fiscal Years, Add Fiscal Year.
- Medium-term planning: MTEF Planning Periods and (where the user's Django permission allows) Create MTEF Framework.
- Analysis and reporting: Budget Reports.
- Governance and administration: Publications, Create Publication, Audit and Activity, Users and Permissions, Django Administration.
- Public access: Public Budget Portal and Public MTEF Documents.

Links are only shown to internal users with the corresponding permission flags already supplied by the project context processor. Public portal links remain visible to all dashboard users.

## Install
1. Stop the Django development server with `Ctrl+C`.
2. Extract this ZIP into the project root (the folder containing `manage.py`).
3. Run `python install_dashboard_module_links.py`.
4. Run `python manage.py check`.
5. Start the server with `python manage.py runserver`.
6. Refresh the dashboard with `Ctrl+Shift+R`.

## Safety
- No database models or records are changed.
- No migrations are created or applied.
- No approved budget records or media files are changed.
- The installer creates timestamped backups of every existing file it edits.
- The installer is repeat-safe; running it again does not duplicate the dashboard section or stylesheet link.

The Dashboard MDA Budget Overview card jumps to the MDA allocation section lower on the same page. MTEF Planning Periods opens the framework index, where the user can select each available planning period. Each area is linked to its module index rather than hardcoding record IDs.
