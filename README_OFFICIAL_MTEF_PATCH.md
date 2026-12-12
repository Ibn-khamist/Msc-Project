# Official MTEF source-data workspace patch

This patch is designed for the current Zamfara MTEF Django project. It adds a source-traceable display of the official 2025–2027 and 2026–2028 EFU-FSP-BPS information supplied with the project.

## What it changes

- Adds `MTEFFramework.official_source_data` as a JSON field.
- Adds the `load_official_mtef_data` management command. It previews by default and writes only when invoked with `--apply`.
- Displays macroeconomic assumptions, aggregate fiscal framework lines, sector allocation schedules, reconciliation information and source-quality warnings in each MTEF framework workspace.
- Fills the existing state-specific macroeconomic assumption fields only where they are blank. Source percentages stored as ratios in Excel are converted to percentage points for the legacy fields (e.g. 0.126 becomes 12.600%).
- Preserves existing narrative entries and assumption values where already present.
- Does not alter annual approved budget FinancialRecord data, PDF publication documents, the media folder, the MTEF status or the existing 2027–2029 framework.

## Apply on Kali Linux

1. Stop Django with `Ctrl+C`.
2. Back up `db.sqlite3` and the complete `media` folder.
3. Extract the ZIP into the folder containing `manage.py`.
4. Run `python apply_official_mtef_workspace_patch.py`.
5. Run `python manage.py makemigrations mtef` and inspect the generated migration. It should add only the `official_source_data` JSON field to `MTEFFramework`.
6. Run `python manage.py migrate` and `python manage.py check`.
7. Run `python manage.py load_official_mtef_data` first. This is a dry run and makes no database changes.
8. Review the preview. Then run `python manage.py load_official_mtef_data --apply` to populate the two matching frameworks.
9. Run `python manage.py runserver` and inspect the 2025–2027 and 2026–2028 MTEF workspaces.

## Source-data cautions

- The 2025–2027 workbook supplies national GDP-growth and inflation assumptions, but its state GDP-growth and state inflation cells are blank. These remain blank in the legacy state-specific assumption fields; national figures appear in the separate official source table.
- The 2025–2027 sector-allocation workbook does not provide complete sector-level personnel and overhead schedules. Its capital sheet contains only a limited Education, Science & Technology row. These are displayed as the supplied data, not represented as complete sector ceilings.
- The 2026–2028 workbook has an unstated unit for nominal State GDP values. The raw figures are displayed with a unit warning.
- The 2026–2028 sector schedules do not fully reconcile to the aggregate macro-fiscal framework for overhead and capital. The differences are visible and flagged for review.
- Some workbook formula/error cells and sector rows with missing labels are retained as review issues rather than converted into invented values.
- Revenue framework lines and sector allocations are stored in the framework's source JSON with worksheet/cell references. They are not automatically converted into `MTEFRevenueProjection` records because the aggregate source lines are not consistently mapped to individual `EconomicCode` records. Likewise, sector ceilings are not forced into MDA-based ceiling records.

## Approval and publication

The import command does not approve either framework and does not make any document public. Both frameworks remain in their existing status. Review the displayed quality items and source documents before using the framework approval or publication controls.

Keep the database and media backups until the update has been checked.
