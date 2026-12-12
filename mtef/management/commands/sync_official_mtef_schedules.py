import hashlib
import json
import re
import unicodedata
from decimal import Decimal, InvalidOperation
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from budget.models import MDA, EconomicCode
from mtef.models import MTEFFramework
from mtef.official_mtef_models import (
    MTEFOfficialScheduleLine,
    MTEFOfficialMappingRule,
    MTEFOfficialReviewFlag,
)


def _norm(value):
    value = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def _decimal(value):
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", ""))
    except (InvalidOperation, ValueError, TypeError):
        return None


def _line_type_from_section(section):
    section = (section or "").strip().lower()
    if section in {"recurrent revenue", "capital receipts"}:
        return "REVENUE"
    if section in {"recurrent expenditure", "capital expenditure"}:
        return "EXPENDITURE"
    if "financing" in section:
        return "FINANCING"
    if "ratio" in section:
        return "FISCAL_RATIO"
    if "opening balance" in section:
        return "OPENING_BALANCE"
    return "OTHER_FISCAL"


def _is_aggregate(label, section):
    text = (label or "").strip().lower()
    return (
        text.startswith("total ")
        or text == "total"
        or "fiscal summary" in (section or "").lower()
        or "ratio" in (section or "").lower()
        or text.startswith("growth in ")
    )


# Clear, one-to-one sector labels from the supplied schedule to the matching
# lead ministry/MDA in the same supplied MDA reference register. These are
# created as SUGGESTED mappings and still require explicit administrator confirmation.
SECTOR_ALIASES = {
    "agriculture": "MINISTRY OF AGRICULTURE",
    "auditor general": "OFFICE OF THE AUDITOR GENERAL (STATE)",
    "budget & planning": "MINISTRY OF BUDGET AND PLANNING",
    "commerce, industry & tourism": "MINISTRY OF COMMERCE, INDUSTRY & TOURISM",
    "education, science & technology": "MINISTRY OF EDUCATION, SCIENCE AND TECHNOLOGY",
    "environment & natural resources": "MINISTRY OF ENVIRONMENT AND NATURAL RESOURCES",
    "finance": "MINISTRY OF FINANCE",
    "head of service": "PUBLIC SERVICE OFFICE",
    "health": "MINISTRY OF HEALTH",
    "housnig & urban development": "MINISTRY OF HOUSING AND URBAN DEVELOPMENT",
    "information and culture": "MINISTRY OF INFORMATION AND CULTURE",
    "internal security & home affairs": "MINISTRY OF INTERNAL SECURITY AND HOME AFFAIRS",
    "justice": "MINISTRY OF JUSTICE",
    "local government & chieftancy": "MINISTRY FOR LOCAL GOVERNMENT AFFAIRS",
    "religious affairs": "MINISTRY FOR RELIGIOUS AFFAIRS",
    "secretary to the state government": "STATE EXECUTIVE COUNCIL SECRETARIAT",
    "state assembly": "ZAMFARA STATE HOUSE OF ASSEMBLY",
    "state independent electoral commission": "ZAMFARA STATE INDEPENDENT ELECTORAL COMMISSION",
    "women & social development": "MINISTRY OF WOMEN AND SOCIAL DEVELOPMENT",
    "works and infrastructure": "MINISTRY OF WORKS AND INFRASTRUCTURE",
    "youth & sports development": "MINISTRY OF YOUTH AND SPORTS DEVELOPMENT",
}


class Command(BaseCommand):
    help = "Synchronise official MTEF fiscal and sector schedules into auditable database rows. Dry-run unless --apply is supplied."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true", help="Write source schedule rows and review flags to the database.")

    def handle(self, *args, **options):
        mode = "APPLY" if options["apply"] else "DRY RUN"
        self.stdout.write(f"Official MTEF schedule synchronisation — {mode}")
        frameworks = MTEFFramework.objects.filter(start_year__in=[2025, 2026], end_year__in=[2027, 2028])
        total_lines = total_flags = total_suggestions = 0
        for framework in frameworks:
            payload = framework.official_source_data or {}
            if not payload:
                self.stdout.write(self.style.WARNING(f"{framework.start_year}-{framework.end_year}: no official_source_data; skipped"))
                continue
            fiscal = payload.get("fiscal_framework_lines", [])
            sectors = payload.get("sector_allocations", [])
            flags = payload.get("quality_issues", [])
            summaries = {}
            for summary in payload.get("sector_sheet_summaries", []):
                for year_text, values in (summary.get("years") or {}).items():
                    diff = _decimal(values.get("difference_percent"))
                    if diff is not None and abs(diff) > Decimal("0.05"):
                        summaries[(int(year_text), summary.get("category", "").upper())] = True
            planned = []
            for row in fiscal:
                label = row.get("item_label", "")
                section = row.get("section", "")
                line_type = _line_type_from_section(section)
                value = row.get("value")
                planned.append({
                    "fiscal_year": int(row.get("fiscal_year")),
                    "line_type": line_type,
                    "section": section,
                    "item_label": label,
                    "sector_name": "",
                    "amount": _decimal(value),
                    "raw_value": "" if _decimal(value) is not None else str(value or ""),
                    "unit": row.get("unit", ""),
                    "share": None,
                    "source_file": row.get("source_file", ""),
                    "source_sheet": row.get("source_sheet", ""),
                    "source_cell": row.get("source_cell", ""),
                    "share_cell": "",
                    "is_aggregate": _is_aggregate(label, section),
                    "requires_review": bool(row.get("requires_review")),
                    "review_note": row.get("review_note", ""),
                })
            for row in sectors:
                category = (row.get("category") or "OTHER").upper()
                fiscal_year = int(row.get("fiscal_year"))
                line_type = "SECTOR_" + category
                label = (row.get("sector_name") or "").strip()
                requires_review = bool(row.get("requires_review")) or summaries.get((fiscal_year, category), False)
                note = row.get("review_note", "")
                if summaries.get((fiscal_year, category), False):
                    note = (note + " ").strip() + " Source schedule reconciliation variance exceeds 0.05%; administrator review required."
                if not label or label.lower().startswith("unlabelled sector"):
                    requires_review = True
                    note = (note + " ").strip() + " Source sector label is missing; do not map to an MDA without source confirmation."
                planned.append({
                    "fiscal_year": fiscal_year,
                    "line_type": line_type,
                    "section": category.title() + " Sector Allocation",
                    "item_label": label,
                    "sector_name": label,
                    "amount": _decimal(row.get("ceiling_amount")),
                    "raw_value": "" if _decimal(row.get("ceiling_amount")) is not None else str(row.get("ceiling_amount") or ""),
                    "unit": "NGN",
                    "share": _decimal(row.get("share")),
                    "source_file": row.get("source_file", ""),
                    "source_sheet": row.get("source_sheet", ""),
                    "source_cell": row.get("source_cell", ""),
                    "share_cell": row.get("share_cell", ""),
                    "is_aggregate": False,
                    "requires_review": requires_review,
                    "review_note": note,
                })

            total_lines += len(planned)
            total_flags += len(flags)
            self.stdout.write(f"{framework.start_year}-{framework.end_year}: {len(fiscal)} fiscal lines; {len(sectors)} sector rows; {len(flags)} source flags")
            if not options["apply"]:
                continue

            with transaction.atomic():
                for row in planned:
                    identity = "|".join([
                        str(framework.pk), str(row["fiscal_year"]), row["line_type"],
                        row["source_sheet"], row["source_cell"], row["item_label"], row["section"],
                    ])
                    fingerprint = hashlib.sha256(identity.encode("utf-8")).hexdigest()
                    defaults = {**row, "source_fingerprint": fingerprint}
                    obj, created = MTEFOfficialScheduleLine.objects.get_or_create(
                        framework=framework,
                        fiscal_year=row["fiscal_year"],
                        source_fingerprint=fingerprint,
                        defaults=defaults,
                    )
                    if not created:
                        # Refresh only extracted source fields. Preserve manual mappings and review decisions.
                        for field, value in row.items():
                            if field not in {"review_status", "reviewer", "reviewed_at", "reviewer_notes"}:
                                setattr(obj, field, value)
                        obj.save()

                for issue in flags:
                    description = str(issue).strip()
                    if not description:
                        continue
                    key = hashlib.sha256(description.encode("utf-8")).hexdigest()
                    MTEFOfficialReviewFlag.objects.get_or_create(
                        framework=framework,
                        source_key=key,
                        defaults={"category": "SOURCE_QUALITY", "description": description},
                    )

                total_suggestions += self._seed_suggestions(framework)

        if not frameworks.exists():
            raise CommandError("No matching 2025-2027 or 2026-2028 MTEF frameworks were found.")
        self.stdout.write(f"Source schedule rows prepared: {total_lines}")
        self.stdout.write(f"Source review flags prepared: {total_flags}")
        if options["apply"]:
            self.stdout.write(self.style.SUCCESS("Official schedules synchronised. Existing manual projections and annual approved budgets were not modified."))
            self.stdout.write(f"Suggested mappings created: {total_suggestions}. Suggestions are NOT confirmed and cannot be used for financial projection import until reviewed.")
        else:
            self.stdout.write(self.style.WARNING("Preview only. No database changes. Re-run with --apply to synchronise."))

    def _seed_suggestions(self, framework):
        mdas = list(MDA.objects.all())
        codes = list(EconomicCode.objects.filter(category__in=["REVENUE", "CAPITAL_RECEIPTS"]))
        mda_by_norm = {_norm(mda.name): mda for mda in mdas}
        code_by_norm = {_norm(code.name): code for code in codes}
        created_count = 0
        source = framework.official_source_data or {}
        sector_labels = sorted({(r.get("sector_name") or "").strip() for r in source.get("sector_allocations", []) if (r.get("sector_name") or "").strip() and not (r.get("sector_name") or "").lower().startswith("unlabelled")})
        for label in sector_labels:
            target_name = SECTOR_ALIASES.get(label.lower(), label.upper())
            target = mda_by_norm.get(_norm(target_name)) or mda_by_norm.get(_norm(label))
            if target:
                _, created = MTEFOfficialMappingRule.objects.get_or_create(
                    framework=framework,
                    mapping_type=MTEFOfficialMappingRule.MappingType.SECTOR_MDA,
                    source_label=label,
                    defaults={
                        "mda": target,
                        "status": MTEFOfficialMappingRule.Status.SUGGESTED,
                        "suggestion_reason": "Primary sector label matched to the corresponding MDA reference name; administrator confirmation required.",
                    },
                )
                created_count += int(created)

        revenue_labels = sorted({(r.get("item_label") or "").strip() for r in source.get("fiscal_framework_lines", []) if r.get("section") in {"Recurrent Revenue", "Capital Receipts"} and not _is_aggregate(r.get("item_label", ""), r.get("section", ""))})
        aliases = {"vat": "share of vat"}
        for label in revenue_labels:
            target_name = aliases.get(label.lower(), label)
            target = code_by_norm.get(_norm(target_name))
            if target:
                _, created = MTEFOfficialMappingRule.objects.get_or_create(
                    framework=framework,
                    mapping_type=MTEFOfficialMappingRule.MappingType.REVENUE_CODE,
                    source_label=label,
                    defaults={
                        "economic_code": target,
                        "status": MTEFOfficialMappingRule.Status.SUGGESTED,
                        "suggestion_reason": "Exact economic-code name or explicit VAT abbreviation match; administrator confirmation required.",
                    },
                )
                created_count += int(created)
        return created_count
