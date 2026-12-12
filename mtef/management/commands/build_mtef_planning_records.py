from collections import defaultdict
from decimal import Decimal

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from mtef.models import MTEFFramework, MTEFRevenueProjection, MTEFExpenditureCeiling
from mtef.official_mtef_models import MTEFOfficialScheduleLine, MTEFOfficialMappingRule


ZERO = Decimal("0.00")


def _revenue_category(label, section):
    text = (label or "").lower()
    if (section or "") == "Capital Receipts":
        return MTEFRevenueProjection.RevenueCategory.CAPITAL
    if "vat" in text:
        return MTEFRevenueProjection.RevenueCategory.VAT
    if "igr" in text or "internally generated" in text:
        return MTEFRevenueProjection.RevenueCategory.IGR
    if "grant" in text:
        return MTEFRevenueProjection.RevenueCategory.GRANTS
    if any(word in text for word in ("statutory", "derivation", "federation account")):
        return MTEFRevenueProjection.RevenueCategory.FAAC
    return MTEFRevenueProjection.RevenueCategory.OTHER


class Command(BaseCommand):
    help = "Build mapped MTEF revenue projections and MDA expenditure ceilings. Dry-run unless --apply is supplied."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Create mapped records; existing manual records are never overwritten.")
        parser.add_argument("--framework", type=int, help="Limit operation to one MTEF framework primary key.")

    def handle(self, *args, **options):
        frameworks = MTEFFramework.objects.all()
        if options.get("framework"):
            frameworks = frameworks.filter(pk=options["framework"])
        frameworks = frameworks.filter(start_year__in=[2025, 2026], end_year__in=[2027, 2028])
        if not frameworks.exists():
            raise CommandError("No matching MTEF frameworks found.")

        mode = "APPLY" if options["apply"] else "DRY RUN"
        self.stdout.write(f"Mapped MTEF financial-record build — {mode}")
        totals = {"revenue_new": 0, "revenue_update": 0, "revenue_skip": 0, "ceiling_new": 0, "ceiling_update": 0, "ceiling_skip": 0, "blocked": 0}

        for framework in frameworks:
            if framework.status != "DRAFT":
                self.stdout.write(self.style.WARNING(f"{framework.start_year}-{framework.end_year}: not Draft; no records will be built."))
                continue
            rules = {
                (rule.mapping_type, rule.source_label): rule
                for rule in MTEFOfficialMappingRule.objects.filter(framework=framework, status="CONFIRMED")
            }
            lines = list(MTEFOfficialScheduleLine.objects.filter(framework=framework).select_related("framework"))
            revenue_groups = defaultdict(list)
            ceiling_groups = defaultdict(list)

            for line in lines:
                if line.amount is None or line.is_aggregate or line.review_status == "REJECTED":
                    continue
                if line.requires_review and line.review_status != "VERIFIED":
                    totals["blocked"] += 1
                    continue
                if line.line_type == "REVENUE":
                    rule = rules.get(("REVENUE_CODE", line.item_label))
                    if not rule or not rule.economic_code_id:
                        continue
                    category = _revenue_category(line.item_label, line.section)
                    key = (line.fiscal_year, rule.economic_code_id, category)
                    revenue_groups[key].append(line)
                elif line.line_type.startswith("SECTOR_"):
                    rule = rules.get(("SECTOR_MDA", line.sector_name or line.item_label))
                    if not rule or not rule.mda_id:
                        continue
                    category = line.line_type.replace("SECTOR_", "", 1)
                    if category not in {"PERSONNEL", "OVERHEAD", "CAPITAL"}:
                        continue
                    key = (line.fiscal_year, rule.mda_id, category)
                    ceiling_groups[key].append(line)

            self.stdout.write(f"\n{framework.start_year}-{framework.end_year}: {len(revenue_groups)} revenue groups; {len(ceiling_groups)} MDA ceiling groups; {sum(len(v) for v in revenue_groups.values()) + sum(len(v) for v in ceiling_groups.values())} source lines mapped; {totals['blocked']} review-blocked source lines so far.")

            for (year, code_id, category), source_lines in revenue_groups.items():
                amount = sum((line.amount for line in source_lines), ZERO)
                refs = "; ".join(f"{line.source_sheet}!{line.source_cell}" for line in source_lines)
                note = "[OFFICIAL_MTEF_SOURCE_IMPORT] Source schedule: " + refs
                existing = MTEFRevenueProjection.objects.filter(
                    framework=framework, fiscal_year=year, economic_code_id=code_id, revenue_category=category
                ).first()
                action = "create"
                if existing:
                    if existing.notes.startswith("[OFFICIAL_MTEF_SOURCE_IMPORT]"):
                        action = "update"
                    else:
                        action = "skip"
                if action == "create":
                    totals["revenue_new"] += 1
                    if options["apply"]:
                        MTEFRevenueProjection.objects.create(
                            framework=framework, fiscal_year=year, economic_code_id=code_id,
                            revenue_category=category, projected_amount=amount,
                            assumptions="Imported from confirmed official EFU-FSP-BPS source schedule.", notes=note,
                        )
                elif action == "update":
                    totals["revenue_update"] += 1
                    if options["apply"]:
                        existing.projected_amount = amount
                        existing.assumptions = "Imported from confirmed official EFU-FSP-BPS source schedule."
                        existing.notes = note
                        existing.save(update_fields=["projected_amount", "assumptions", "notes", "updated_at"])
                else:
                    totals["revenue_skip"] += 1
                    self.stdout.write(self.style.WARNING(f"  Revenue conflict preserved: FY{year}, economic code ID {code_id}, {category} already has a manually entered projection."))

            for (year, mda_id, category), source_lines in ceiling_groups.items():
                amount = sum((line.amount for line in source_lines), ZERO)
                refs = "; ".join(f"{line.source_sheet}!{line.source_cell}" for line in source_lines)
                note = "[OFFICIAL_MTEF_SOURCE_IMPORT] Source schedule: " + refs
                existing = MTEFExpenditureCeiling.objects.filter(
                    framework=framework, fiscal_year=year, mda_id=mda_id, expenditure_category=category
                ).first()
                action = "create"
                if existing:
                    if existing.notes.startswith("[OFFICIAL_MTEF_SOURCE_IMPORT]"):
                        action = "update"
                    else:
                        action = "skip"
                if action == "create":
                    totals["ceiling_new"] += 1
                    if options["apply"]:
                        MTEFExpenditureCeiling.objects.create(
                            framework=framework, fiscal_year=year, mda_id=mda_id,
                            expenditure_category=category, ceiling_amount=amount,
                            justification="Imported from confirmed official EFU-FSP-BPS sector schedule.", notes=note,
                        )
                elif action == "update":
                    totals["ceiling_update"] += 1
                    if options["apply"]:
                        existing.ceiling_amount = amount
                        existing.justification = "Imported from confirmed official EFU-FSP-BPS sector schedule."
                        existing.notes = note
                        existing.save(update_fields=["ceiling_amount", "justification", "notes", "updated_at"])
                else:
                    totals["ceiling_skip"] += 1
                    self.stdout.write(self.style.WARNING(f"  Ceiling conflict preserved: FY{year}, MDA ID {mda_id}, {category} already has a manually entered ceiling."))

        if options["apply"]:
            self.stdout.write(self.style.SUCCESS("Mapped MTEF records saved. No approved annual budget FinancialRecord rows were changed."))
        else:
            self.stdout.write(self.style.WARNING("Preview only. No MTEFRevenueProjection or MTEFExpenditureCeiling records were changed."))
        for key, value in totals.items():
            self.stdout.write(f"{key.replace('_', ' ').title()}: {value}")
        self.stdout.write("Only confirmed mappings are used. Source lines flagged for review remain excluded until explicitly reviewed. Existing manual projections/ceilings are protected.")
