
from pathlib import Path
from decimal import Decimal, InvalidOperation
from collections import defaultdict
import hashlib

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from openpyxl import load_workbook

from budget.models import FinancialRecord


# Excel column positions are zero-based.
SHEETS = {
    "1. Rec Revenue": {
        "category": "REVENUE",
        "amount": 9,       # J
        "mda_code": 0,     # A
        "mda_name": 16,    # Q
        "economic_code": 1,  # B
        "economic_name": 17, # R
        "funding_code": 2,   # C
        "funding_name": 18,  # S
    },
    "2. Personnel": {
        "category": "PERSONNEL",
        "amount": 12,      # M
        "mda_code": 0,     # A
        "mda_name": 19,    # T
        "economic_code": 1,  # B
        "economic_name": 20, # U
        "funding_code": 4,   # E
        "funding_name": 23,  # X
        "programme_code": 5, # F
        "programme_name": 24, # Y
    },
    "3. Overhead": {
        "category": "OVERHEAD",
        "amount": 12,      # M
        "mda_code": 0,     # A
        "mda_name": 19,    # T
        "economic_code": 1,  # B
        "economic_name": 20, # U
        "funding_code": 4,   # E
        "funding_name": 23,  # X
        "programme_code": 5, # F
        "programme_name": 24, # Y
    },
    "4. Capital Expenditure": {
        "category": "CAPITAL_EXPENDITURE",
        "amount": 16,      # Q
        "mda_code": 5,     # F
        "mda_name": 29,    # AD
        "economic_code": 7,  # H
        "economic_name": 30, # AE
        "programme_code": 3, # D
        "description": 6,   # G
        # Up to three funding code/amount pairs:
        "funding_pairs": [(22, 23), (24, 25), (26, 27)],
    },
    "5. Capital Receipts": {
        "category": "CAPITAL_RECEIPTS",
        "amount": 12,      # M
        "mda_code": 2,     # C
        "mda_name": 19,    # T
        "economic_code": 4,  # E
        "economic_name": 20, # U
        "funding_code": 5,   # F
        "funding_name": 21,  # V
        "description": 3,   # D
    },
}


def cell(row, index):
    if index is None or index >= len(row):
        return None
    return row[index]


def clean_text(value):
    if value is None:
        return ""

    text = str(value).strip()

    if text.lower() in {"none", "nan"}:
        return ""

    return text


def clean_code(value):
    """Convert Excel codes to strings without adding .0 to numeric codes."""
    if value is None:
        return ""

    if isinstance(value, bool):
        return str(value)

    if isinstance(value, float) and value.is_integer():
        return str(int(value))

    return str(value).strip()


def parse_amount(value):
    if value is None or isinstance(value, bool):
        raise ValueError("Amount is blank or invalid")

    if isinstance(value, str):
        value = value.replace(",", "").strip()

        if not value or value.startswith("#"):
            raise ValueError("Amount is blank or contains an Excel error")

    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValueError(f"Invalid amount: {value}")

    if not amount.is_finite():
        raise ValueError("Amount is not a finite number")

    if amount < 0:
        raise ValueError("Negative amount encountered")

    return amount.quantize(Decimal("0.01"))


def file_sha256(path):
    digest = hashlib.sha256()

    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


class Command(BaseCommand):
    help = "Preview the 2026 Zamfara approved budget workbook without importing it."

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
            help="Path to the 2026 approved budget Excel workbook.",
        )

    def handle(self, *args, **options):
        file_path = Path(options["file"])

        if not file_path.exists():
            raise CommandError(
                f"Workbook not found: {file_path}\n"
                "Check the file location or provide the correct path using --file."
            )

        self.stdout.write(self.style.NOTICE(
            f"Reading workbook: {file_path}"
        ))

        workbook_hash = file_sha256(file_path)

        self.stdout.write("Workbook SHA-256 calculated.")
        self.stdout.write("Opening workbook in read-only mode...")

        try:
            workbook = load_workbook(
                filename=file_path,
                read_only=True,
                data_only=True,
            )
        except Exception as exc:
            raise CommandError(f"Could not open workbook: {exc}")

        missing_sheets = [
            name for name in SHEETS if name not in workbook.sheetnames
        ]

        if missing_sheets:
            workbook.close()
            raise CommandError(
                "Missing expected worksheet(s): "
                + ", ".join(missing_sheets)
            )

        existing_fingerprints = set(
            FinancialRecord.objects.values_list("fingerprint", flat=True)
        )

        totals = defaultdict(lambda: Decimal("0.00"))
        sheet_results = {}
        all_errors = []
        grand_valid_rows = 0
        grand_invalid_rows = 0
        grand_blank_rows = 0
        grand_zero_rows = 0
        grand_existing_rows = 0

        for sheet_name, config in SHEETS.items():
            worksheet = workbook[sheet_name]

            valid_rows = 0
            invalid_rows = 0
            blank_rows = 0
            zero_rows = 0
            existing_rows = 0
            sheet_total = Decimal("0.00")

            self.stdout.write("")
            self.stdout.write(self.style.HTTP_INFO(
                f"Checking: {sheet_name}"
            ))

            for row_number, row in enumerate(
                worksheet.iter_rows(values_only=True),
                start=1,
            ):
                if row_number == 1:
                    continue

                amount_value = cell(row, config["amount"])

                # Check whether this is an entirely empty source row.
                relevant_indexes = [
                    value for key, value in config.items()
                    if isinstance(value, int)
                ]

                for pair in config.get("funding_pairs", []):
                    relevant_indexes.extend(pair)

                if not any(
                    clean_text(cell(row, index))
                    for index in relevant_indexes
                ):
                    blank_rows += 1
                    continue

                errors = []

                try:
                    amount = parse_amount(amount_value)
                except ValueError as exc:
                    errors.append(str(exc))
                    amount = None

                # Skip zero-value rows before classification validation.
                # The source workbook intentionally returns blank
                # classification names for rows with no financial values.
                if amount == Decimal("0.00"):
                    zero_rows += 1
                    continue

                mda_code = clean_code(cell(row, config.get("mda_code")))
                mda_name = clean_text(cell(row, config.get("mda_name")))
                economic_code = clean_code(
                    cell(row, config.get("economic_code"))
                )
                economic_name = clean_text(
                    cell(row, config.get("economic_name"))
                )

                if not mda_code or not mda_name:
                    errors.append("MDA code or name is missing")

                if not economic_code or not economic_name:
                    errors.append("Economic code or name is missing")

                if errors:
                    invalid_rows += 1

                    if len(all_errors) < 30:
                        all_errors.append(
                            f"{sheet_name}, row {row_number}: "
                            + "; ".join(errors)
                        )
                    continue


                # One fingerprint per original source row.
                fingerprint_source = (
                    f"{workbook_hash}|{sheet_name}|{row_number}"
                )
                fingerprint = hashlib.sha256(
                    fingerprint_source.encode("utf-8")
                ).hexdigest()

                if fingerprint in existing_fingerprints:
                    existing_rows += 1
                    continue

                valid_rows += 1
                sheet_total += amount

                # Keep all capital expenditure funding allocations visible.
                if "funding_pairs" in config:
                    allocations = []

                    for code_index, amount_index in config["funding_pairs"]:
                        funding_code = clean_code(cell(row, code_index))
                        funding_amount = cell(row, amount_index)

                        if funding_code or funding_amount is not None:
                            allocations.append(
                                f"{funding_code}: {funding_amount}"
                            )

                    if allocations:
                        self.stdout.write(
                            f"  Funding allocations at row {row_number}: "
                            + " | ".join(allocations)
                        )

            category = config["category"]
            totals[category] += sheet_total

            sheet_results[sheet_name] = {
                "valid": valid_rows,
                "invalid": invalid_rows,
                "blank": blank_rows,
                "zero": zero_rows,
                "existing": existing_rows,
                "total": sheet_total,
            }

            grand_valid_rows += valid_rows
            grand_invalid_rows += invalid_rows
            grand_blank_rows += blank_rows
            grand_zero_rows += zero_rows
            grand_existing_rows += existing_rows

            self.stdout.write(
                f"  New valid rows: {valid_rows:,}"
            )
            self.stdout.write(
                f"  Invalid rows: {invalid_rows:,}"
            )
            self.stdout.write(
                f"  Blank rows: {blank_rows:,}"
            )
            self.stdout.write(
                f"  Zero amount rows: {zero_rows:,}"
            )
            self.stdout.write(
                f"  Already imported rows: {existing_rows:,}"
            )
            self.stdout.write(
                f"  Total: NGN {sheet_total:,.2f}"
            )

        workbook.close()

        self.stdout.write("")
        self.stdout.write(self.style.SUCCESS(
            "========== 2026 BUDGET PREVIEW SUMMARY =========="
        ))

        for category, total in totals.items():
            self.stdout.write(
                f"{category.replace('_', ' '):25} "
                f"NGN {total:,.2f}"
            )

        grand_total = sum(totals.values(), Decimal("0.00"))

        self.stdout.write("-" * 65)
        self.stdout.write(
            f"{'GRAND TOTAL':25} NGN {grand_total:,.2f}"
        )

        self.stdout.write("")
        self.stdout.write(f"New valid rows:       {grand_valid_rows:,}")
        self.stdout.write(f"Invalid rows:         {grand_invalid_rows:,}")
        self.stdout.write(f"Blank rows:           {grand_blank_rows:,}")
        self.stdout.write(f"Zero amount rows:     {grand_zero_rows:,}")
        self.stdout.write(f"Already imported:     {grand_existing_rows:,}")

        if all_errors:
            self.stdout.write("")
            self.stdout.write(self.style.WARNING(
                "Some validation errors (up to 30 shown):"
            ))

            for error in all_errors:
                self.stdout.write(f"  - {error}")

        self.stdout.write("")
        self.stdout.write(self.style.WARNING(
            "PREVIEW ONLY: No budget records were created or changed."
        ))
