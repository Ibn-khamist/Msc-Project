# Zamfara Workspace Sidebar Alignment Patch

## Purpose

This incremental CSS patch addresses authenticated workspace pages whose content is hidden underneath or extends behind the fixed navigation sidebar. It applies one shared layout rule to pages using `.app-shell`, `.sidebar`, and `.main-content`, rather than styling each page separately.

## What it changes

- Gives the desktop main workspace an explicit available width: viewport width minus the 255px sidebar.
- Applies a matching 255px left offset so content begins beside the fixed sidebar.
- Prevents grid, card, form, source-data, and long-text content from forcing the page wider than its workspace.
- Keeps wide financial tables scrollable within their own containers.
- At widths of 850px and below, changes the sidebar to the existing off-canvas drawer pattern and restores the main workspace to full width.
- Adds a cache-buster to the active `base.html` stylesheet link so browsers load the new CSS.

## Installation

1. Stop the Django server with `Ctrl+C`.
2. Back up your database and `media` folder before any application update. This CSS patch itself does not change them.
3. Extract this ZIP into the project root (the folder containing `manage.py`).
4. Activate the project's virtual environment.
5. Run:

   ```bash
   python install_zamfara_sidebar_alignment.py
   python manage.py check
   python manage.py runserver
   ```

6. Hard-refresh the browser with `Ctrl+Shift+R`.

## Safety

The installer backs up `static/css/style.css` and the active `base.html` before changing them. It is repeat-safe. It does not run migrations or modify the database, media, financial records, source-data JSON, MTEF frameworks, or publication documents.

## Scope

The alignment rules apply to authenticated pages built with the shared `.app-shell` layout. Standalone public portal and login pages are intentionally not offset by the authenticated sidebar rules.
