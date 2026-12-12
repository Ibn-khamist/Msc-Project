import json
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from mtef.models import MTEFFramework, MacroeconomicAssumption


MANIFEST_PATH = Path(__file__).resolve().parents[2] / "data" / "official_mtef_data.json"


class Command(BaseCommand):
    help = (
        "Load the source-verified EFU-FSP-BPS information for the 2025-2027 "
        "and 2026-2028 MTEF periods. Defaults to a non-writing preview."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Write the imported MTEF information to the database.",
        )
        parser.add_argument(
            "--replace-source-data",
            action="store_true",
            help=(
                "Replace the framework's official-source JSON data if it is "
                "already populated. Existing manually entered macro fields "
                "and framework narratives are still preserved."
            ),
        )

    @staticmethod
    def as_decimal(value, places):
        if value is None or isinstance(value, (dict, list, bool)):
            return None
        try:
            quantizer = Decimal("1").scaleb(-places)
            return Decimal(str(value)).quantize(
                quantizer, rounding=ROUND_HALF_UP
            )
        except (InvalidOperation, ValueError, TypeError):
            return None

    @staticmethod
    def join_risks(rows):
        blocks = []
        for index, row in enumerate(rows, start=1):
            blocks.append(
                f"{index}. Risk ({row.get('likelihood') or 'Likelihood not stated'}): "
                f"{row.get('risk', '')}\nResponse: {row.get('response', '')}"
            )
        return "\n\n".join(blocks)

    def handle(self, *args, **options):
        apply_changes = options["apply"]
        replace_source_data = options["replace_source_data"]

        if not MANIFEST_PATH.exists():
            raise CommandError(f"Source-data manifest not found: {MANIFEST_PATH}")

        try:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CommandError(f"Could not read source-data manifest: {exc}") from exc

        if manifest.get("schema_version") != 1:
            raise CommandError("Unsupported official MTEF source-data manifest version.")

        frameworks = manifest.get("frameworks") or []
        if not frameworks:
            raise CommandError("The source-data manifest contains no planning periods.")

        # Check every target before writing anything, so a missing framework
        # cannot leave the database half-populated.
        targets = []
        for source in frameworks:
            start = int(source["start_year"])
            end = int(source["end_year"])
            try:
                framework = MTEFFramework.objects.get(
                    start_year=start,
                    end_year=end,
                )
            except MTEFFramework.DoesNotExist as exc:
                raise CommandError(
                    f"MTEF period {start}-{end} was not found. Run the "
                    "register_source_documents command first."
                ) from exc
            targets.append((framework, source))

        self.stdout.write("Official MTEF source-data import preview")
        self.stdout.write("Mode: " + ("APPLY" if apply_changes else "DRY RUN — no database changes"))

        for framework, source in targets:
            existing_source = bool(framework.official_source_data)
            will_load_source = not existing_source or replace_source_data
            self.stdout.write("")
            self.stdout.write(self.style.MIGRATE_HEADING(
                f"{framework.start_year}-{framework.end_year}: {framework.title}"
            ))
            self.stdout.write(
                f"  Macro years: {len(source.get('macro_assumptions', []))}; "
                f"fiscal framework lines: {len(source.get('fiscal_framework_lines', []))}; "
                f"sector rows: {len(source.get('sector_allocations', []))}"
            )
            self.stdout.write(
                f"  Policy priorities: {len(source.get('government_priorities', []))}; "
                f"fiscal assumptions: {len(source.get('fiscal_strategy', []))}; "
                f"fiscal risks: {len(source.get('fiscal_risks', []))}"
            )
            self.stdout.write(f"  Source review flags: {len(source.get('quality_issues', []))}")
            if existing_source and not replace_source_data:
                self.stdout.write(self.style.WARNING(
                    "  Existing official source-data is present; it will be preserved. "
                    "Use --replace-source-data only when you intentionally want to replace it."
                ))
            else:
                self.stdout.write("  Official source-data JSON: ready to load")

            if not apply_changes:
                continue

        if not apply_changes:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                "Preview only. No records were created or changed. "
                "Re-run with --apply after reviewing the preview."
            ))
            return

        created_assumptions = 0
        updated_assumptions = 0
        preserved_assumptions = 0
        updated_frameworks = 0
        preserved_framework_fields = 0

        with transaction.atomic():
            for framework, source in targets:
                # Keep the source-derived records separate from annual approved
                # budget FinancialRecord rows. This command never touches them.
                if not framework.official_source_data or replace_source_data:
                    framework.official_source_data = source

                source_file = source.get("source_workbook", "Official EFU-FSP-BPS workbook")
                source_doc = source.get("source_document", "Official EFU-FSP-BPS report")

                if not framework.fiscal_strategy:
                    framework.fiscal_strategy = (
                        f"Source: {source_doc}\n\n"
                        + "\n".join(source.get("fiscal_strategy", []))
                    )
                else:
                    preserved_framework_fields += 1

                if not framework.government_priorities:
                    framework.government_priorities = (
                        f"Source: {source_doc}\n\n"
                        + "\n".join(source.get("government_priorities", []))
                    )
                else:
                    preserved_framework_fields += 1

                if not framework.fiscal_risks:
                    framework.fiscal_risks = (
                        f"Source: {source_doc}\n\n"
                        + self.join_risks(source.get("fiscal_risks", []))
                    )
                else:
                    preserved_framework_fields += 1

                framework.save(update_fields=[
                    "official_source_data",
                    "fiscal_strategy",
                    "government_priorities",
                    "fiscal_risks",
                    "updated_at",
                ])
                updated_frameworks += 1

                for row in source.get("macro_assumptions", []):
                    year = int(row["fiscal_year"])
                    state_growth = self.as_decimal(row.get("state_gdp_growth_rate"), 3)
                    state_inflation = self.as_decimal(row.get("state_inflation_rate"), 3)
                    # The source workbooks store percentage assumptions as ratios
                    # (for example 0.126); the existing MTEF forms display and
                    # store percentages as 12.600. Convert only state-level values
                    # for the legacy state-specific database fields.
                    values = {
                        "gdp_growth_rate": state_growth * Decimal("100") if state_growth is not None else None,
                        "inflation_rate": state_inflation * Decimal("100") if state_inflation is not None else None,
                        "exchange_rate": self.as_decimal(row.get("exchange_rate"), 4),
                        "crude_oil_price": self.as_decimal(row.get("oil_price_benchmark"), 4),
                        "oil_production": self.as_decimal(row.get("oil_production_benchmark"), 4),
                    }
                    source_cells = row.get("source_cells", {})
                    notes = (
                        f"Imported from {source_file}, {row.get('source_sheet')}. "
                        f"Source cells: {', '.join(f'{k}={v}' for k, v in source_cells.items())}. "
                        "GDP growth and inflation in these legacy model fields are STATE-specific. "
                        "National GDP growth and inflation are displayed separately in the official-source table."
                    )

                    assumption, created = MacroeconomicAssumption.objects.get_or_create(
                        framework=framework,
                        fiscal_year=year,
                        defaults={**values, "notes": notes},
                    )
                    if created:
                        created_assumptions += 1
                        continue

                    changed = []
                    for field, incoming in values.items():
                        if incoming is not None and getattr(assumption, field) is None:
                            setattr(assumption, field, incoming)
                            changed.append(field)
                    if not assumption.notes:
                        assumption.notes = notes
                        changed.append("notes")
                    if changed:
                        assumption.full_clean()
                        assumption.save(update_fields=changed + ["updated_at"])
                        updated_assumptions += 1
                    else:
                        preserved_assumptions += 1

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS("Official MTEF data loaded successfully."))
        self.stdout.write(f"Frameworks updated: {updated_frameworks}")
        self.stdout.write(f"New macro assumption records: {created_assumptions}")
        self.stdout.write(f"Existing macro assumption records completed: {updated_assumptions}")
        self.stdout.write(f"Existing macro assumption records preserved: {preserved_assumptions}")
        self.stdout.write(f"Pre-existing narrative fields preserved: {preserved_framework_fields}")
        self.stdout.write(self.style.WARNING(
            "All framework statuses remain unchanged (Draft). No approved annual budget "
            "financial records were inserted, updated, or deleted. Review the quality flags "
            "in each MTEF workspace before approving or publishing the framework."
        ))
