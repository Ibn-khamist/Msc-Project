
from pathlib import Path
from collections import defaultdict
import hashlib
import re

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from openpyxl import load_workbook

from budget.models import (
    FiscalYear,
    MDA,
    EconomicCode,
    FundingSource,
    Programme,
)


ECONOMIC_LOOKUPS = [
    ("REVENUE", "REV.C", 1201, 2200, 6, 7),
    ("CAPITAL_RECEIPTS", "REV.C", 1201, 2200, 8, 9),
    ("PERSONNEL", "EXP.C", 1201, 2200, 11, 14),
    ("OVERHEAD", "EXP.C", 1201, 2200, 12, 15),
    ("CAPITAL_EXPENDITURE", "EXP.C", 1201, 2200, 13, 16),
]


def clean_code(cell):
    """Preserve Excel classification codes, including leading zeros."""

    value = cell.value

    if value is None:
        return ""

    if isinstance(value, bool):
        return ""

    if isinstance(value, (int, float)):
        if isinstance(value, float):
            if not value.is_integer():
                raise ValueError(
                    f"Non-integer classification code: {value}"
                )

        number = int(value)

        number_format = (
            cell.number_format or ""
        ).split(";")[0].strip()

        if re.fullmatch(r"0+", number_format):
            return str(number).zfill(len(number_format))

        return str(number)

    return str(value).strip()


def clean_name(value):
    """Remove empty and Excel error values."""

    if value is None:
        return ""

    name = str(value).strip()

    if not name or name.upper().startswith("#"):
        return ""

    return name


def read_lookup(
    workbook,
    sheet_name,
    start_row,
    end_row,
    code_column,
    name_column,
):
    """Read an official code/name lookup without editing the workbook."""

    worksheet = workbook[sheet_name]

    first_column = min(code_column, name_column)
    last_column = max(code_column, name_column)

    references = {}
    problems = []

    for row_number, row in enumerate(
        worksheet.iter_rows(
            min_row=start_row,
            max_row=end_row,
            min_col=first_column,
            max_col=last_column,
        ),
        start=start_row,
    ):
        code_cell = row[code_column - first_column]
        name_cell = row[name_column - first_column]

        code = clean_code(code_cell)
        name = clean_name(name_cell.value)

        if not code and not name:
            continue

        if not code or not name:
            problems.append(
                f"{sheet_name}, row {row_number}: "
                f"incomplete reference (code={code!r}, name={name!r})"
            )
            continue

        if code in references and references[code] != name:
            problems.append(
                f"{sheet_name}, row {row_number}: "
                f"conflicting names for code {code}"
            )
            continue

        references[code] = name

    return references, problems


def workbook_sha256(file_path):
    digest = hashlib.sha256()

    with open(file_path, "rb") as source:
        for chunk in iter(
            lambda: source.read(1024 * 1024),
            b"",
        ):
            digest.update(chunk)

    return digest.hexdigest()


def build_references(workbook):
    """Extract all five official reference datasets."""

    required_sheets = {
        "ADMIN.C",
        "REV.C",
        "EXP.C",
        "FUND.C",
        "PROG.C",
    }

    missing = required_sheets - set(workbook.sheetnames)

    if missing:
        raise CommandError(
            "Missing workbook lookup sheets: "
            + ", ".join(sorted(missing))
        )

    problems = []

    # 1. MDA references
    mdas, errors = read_lookup(
        workbook,
        "ADMIN.C",
        1701,
        3200,
        2,  # B: MDA code
        4,  # D: MDA name
    )
    problems.extend(errors)

    # 2. Economic references
    economics = {}

    for category, sheet, start, end, code_col, name_col in ECONOMIC_LOOKUPS:

        items, errors = read_lookup(
            workbook,
            sheet,
            start,
            end,
            code_col,
            name_col,
        )

        problems.extend(errors)

        for code, name in items.items():

            if code in economics:
                previous_name, previous_category = economics[code]

                if previous_name != name or previous_category != category:
                    problems.append(
                        f"Economic code {code} appears in conflicting "
                        f"categories or has conflicting names: "
                        f"{previous_category}/{previous_name} versus "
                        f"{category}/{name}"
                    )
                continue

            economics[code] = (name, category)

    # 3. Funding sources
    funding, errors = read_lookup(
        workbook,
        "FUND.C",
        601,
        800,
        2,  # B: Funding code
        3,  # C: Funding name
    )
    problems.extend(errors)

    # 4. Programmes
    programmes, errors = read_lookup(
        workbook,
        "PROG.C",
        701,
        1200,
        2,  # B: Six-digit programme code
        4,  # D: Programme name
    )
    problems.extend(errors)

    if problems:
        raise CommandError(
            "Reference-data validation failed:\n"
            + "\n".join(f"- {p}" for p in problems[:40])
        )

    return {
        "mdas": mdas,
        "economics": economics,
        "funding": funding,
        "programmes": programmes,
    }


class Command(BaseCommand):

    help = (
        "Validate or load the official 2026 budget reference data. "
        "Dry-run is the default; use --apply to save changes."
    )

    def add_arguments(self, parser):

        parser.add_argument(
            "--file",
            type=str,
            default=str(
                Path(settings.BASE_DIR)
                / "data"
                / "source"
                / "ZAMFARA State FY 2026 Budget Consolidation NGF Final Ridwan.xlsx"
            ),
            help="Path to the approved budget workbook.",
        )

        parser.add_argument(
            "--apply",
            action="store_true",
            help="Actually save the reference data to SQLite.",
        )

    def inspect_existing(self, references):

        results = {}

        datasets = [
            ("mdas", MDA, "name"),
            ("economics", EconomicCode, "name"),
            ("funding", FundingSource, "name"),
            ("programmes", Programme, "name"),
        ]

        conflicts = []

        for dataset_name, model, name_field in datasets:

            existing = {
                obj.code: obj
                for obj in model.objects.all()
            }

            source = references[dataset_name]

            new_count = 0
            existing_count = 0
            category_fill_count = 0

            for code, item in source.items():

                if dataset_name == "economics":
                    name, category = item
                else:
                    name = item
                    category = None

                obj = existing.get(code)

                if obj is None:
                    new_count += 1
                    continue

                existing_count += 1

                if getattr(obj, name_field) != name:
                    conflicts.append(
                        f"{dataset_name}: {code} has a different "
                        f"existing name: {obj.name!r} versus {name!r}"
                    )

                if dataset_name == "economics":
                    if obj.category and obj.category != category:
                        conflicts.append(
                            f"Economic code {code} has an existing "
                            f"category {obj.category!r}; expected {category!r}"
                        )

                    elif not obj.category:
                        category_fill_count += 1

            results[dataset_name] = {
                "new": new_count,
                "existing": existing_count,
                "category_fill": category_fill_count,
            }

        if conflicts:
            raise CommandError(
                "Existing database reference conflicts detected:\n"
                + "\n".join(f"- {item}" for item in conflicts[:40])
            )

        return results

    def save_references(self, references):

        counts = defaultdict(int)

        with transaction.atomic():

            # Fiscal year
            _, created = FiscalYear.objects.get_or_create(
                year=2026
            )
            counts["fiscal_year"] = int(created)

            # MDAs
            for code, name in references["mdas"].items():

                obj, created = MDA.objects.get_or_create(
                    code=code,
                    defaults={"name": name},
                )

                if obj.name != name:
                    raise CommandError(
                        f"MDA conflict detected for {code}"
                    )

                counts["mdas"] += int(created)

            # Economic codes
            for code, item in references["economics"].items():

                name, category = item

                obj, created = EconomicCode.objects.get_or_create(
                    code=code,
                    defaults={
                        "name": name,
                        "category": category,
                    },
                )

                if obj.name != name:
                    raise CommandError(
                        f"Economic Code conflict detected for {code}"
                    )

                if obj.category and obj.category != category:
                    raise CommandError(
                        f"Economic Code category conflict for {code}"
                    )

                if not obj.category:
                    obj.category = category
                    obj.save(update_fields=["category"])

                counts["economics"] += int(created)

            # Funding sources
            for code, name in references["funding"].items():

                obj, created = FundingSource.objects.get_or_create(
                    code=code,
                    defaults={"name": name},
                )

                if obj.name != name:
                    raise CommandError(
                        f"Funding Source conflict detected for {code}"
                    )

                counts["funding"] += int(created)

            # Programmes
            for code, name in references["programmes"].items():

                obj, created = Programme.objects.get_or_create(
                    code=code,
                    defaults={"name": name},
                )

                if obj.name != name:
                    raise CommandError(
                        f"Programme conflict detected for {code}"
                    )

                counts["programmes"] += int(created)

        return counts

    def handle(self, *args, **options):

        file_path = Path(options["file"])

        if not file_path.exists():
            raise CommandError(
                f"Workbook not found: {file_path}"
            )

        self.stdout.write(
            f"Source workbook: {file_path}"
        )

        digest = workbook_sha256(file_path)

        self.stdout.write(
            f"SHA-256: {digest}"
        )

        self.stdout.write(
            "Reading official reference tables..."
        )

        try:
            workbook = load_workbook(
                filename=file_path,
                read_only=True,
                data_only=True,
            )

        except Exception as exc:
            raise CommandError(
                f"Cannot open workbook: {exc}"
            )

        try:
            references = build_references(workbook)

        finally:
            workbook.close()

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                "REFERENCE SOURCE VALIDATION PASSED"
            )
        )

        for name, values in references.items():
            self.stdout.write(
                f"{name.replace('_', ' ').title():25} "
                f"{len(values):,}"
            )

        results = self.inspect_existing(references)

        self.stdout.write("")
        self.stdout.write(
            "========== DATABASE COMPARISON =========="
        )

        for name, result in results.items():
            self.stdout.write(
                f"{name:15} "
                f"New: {result['new']:4,} | "
                f"Existing: {result['existing']:4,}"
            )

        if not options["apply"]:

            self.stdout.write("")
            self.stdout.write(
                self.style.WARNING(
                    "DRY RUN ONLY: No database records were created or changed."
                )
            )

            self.stdout.write(
                "Use --apply to populate the reference tables."
            )

            return

        self.stdout.write("")
        self.stdout.write(
            self.style.WARNING(
                "Applying reference data inside a database transaction..."
            )
        )

        counts = self.save_references(references)

        self.stdout.write("")
        self.stdout.write(
            self.style.SUCCESS(
                "REFERENCE DATA LOADED SUCCESSFULLY"
            )
        )

        for name, count in counts.items():
            self.stdout.write(
                f"{name.replace('_', ' ').title():25} {count:,}"
            )

        self.stdout.write("")
        self.stdout.write(
            "Existing records were preserved; conflicting names were rejected."
        )
