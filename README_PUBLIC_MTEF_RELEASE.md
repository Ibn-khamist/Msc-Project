# Public MTEF and official source document release

This patch adds an anonymous, read-only public source archive at `/mtef/public/` and a navigation link from the existing Public Budget Portal.

## Public-release scope

The archive is intentionally limited to:

- MTEF source documents attached to the 2025–2027 and 2026–2028 frameworks;
- budget publication source documents attached to FY2025 and FY2026 publications;
- source schedules and review flags for all registered MTEF periods, including the existing 2027–2029 period summary.

It does **not** change MTEF framework status, publication workflow status, approved budget financial records, user permissions, or audit history except for the normal `PUBLISH` audit entries created by the public-visibility command when supported.

Draft MTEF source material is made available for transparency with a prominent notice that it is not an approved or portal-certified MTEF. FY2025 PDF source documents can be visible in this source archive while the FY2025 financial dataset publication remains DRAFT. This does not set the dataset to PUBLISHED.

## Install

1. Stop Django with `Ctrl+C`.
2. Extract this ZIP into the folder containing `manage.py`.
3. Run:

   ```bash
   python install_public_mtef_access.py
   python manage.py check
   ```

No migration is required.

## Public visibility flags

Preview the source-document visibility updates:

```bash
python manage.py publish_official_source_material
```

After reviewing the list of eligible documents, make the official source document flags public:

```bash
python manage.py publish_official_source_material --apply --actor Administrator
```

The command only updates a recognised public Boolean or visibility field on the registered source document models. It does not change parent MTEF or Publication statuses. If the document model does not have a visibility field, the files are still listed in the dedicated public source archive and the command reports that no field was available.

## Verify

Start the server:

```bash
python manage.py runserver
```

Open:

- `http://127.0.0.1:8000/mtef/public/`
- `http://127.0.0.1:8000/governance/public/`

The public MTEF archive is read-only and does not require login. Every draft period and unresolved source warning remains visibly labelled.

## Safety and publication meaning

This is a public source-reference archive, not a substitute for the existing annual budget dataset publication approval workflow. Do not describe a DRAFT MTEF or DRAFT annual dataset as approved or published. The archive preserves the warning text for missing units, formula errors, incomplete sector allocation schedules and reconciliation differences.
