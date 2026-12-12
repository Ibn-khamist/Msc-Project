from collections import Counter
from decimal import Decimal
from openpyxl import load_workbook

from budget.models import (
    MDA, MDAHistoricalCode, EconomicCode,
    Programme, FundingSource
)
from imports.management.commands.preview_2026_budget import (
    SHEETS, cell, clean_code, parse_amount, clean_text
)

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

mda_codes = set(MDA.objects.values_list("code", flat=True))
historical_codes = set(
    MDAHistoricalCode.objects.filter(
        fiscal_year__year=2025
    ).values_list("historical_code", flat=True)
)
economic_codes = set(EconomicCode.objects.values_list("code", flat=True))
programme_codes = set(Programme.objects.values_list("code", flat=True))
funding_codes = set(FundingSource.objects.values_list("code", flat=True))

errors = Counter()
affected_rows = Counter()
examples = {}

workbook = load_workbook(path, read_only=True, data_only=True)

try:
    for sheet_name, config in SHEETS.items():
        sheet = workbook[sheet_name]

        for row_number, row in enumerate(
            sheet.iter_rows(min_row=2, values_only=True),
            start=2
        ):
            amount_value = cell(row, config["amount"])

            try:
                amount = parse_amount(amount_value)
            except ValueError:
                continue

            if amount == Decimal("0.00"):
                continue

            row_errors = set()

            mda_code = clean_code(cell(row, config["mda_code"]))
            economic_code = clean_code(cell(row, config["economic_code"]))
            programme_original = clean_code(
                cell(row, config.get("programme_code"))
            )
            programme_code = programme_original[:6]

            if mda_code not in mda_codes and mda_code not in historical_codes:
                row_errors.add(("MDA", mda_code))

            if economic_code not in economic_codes:
                row_errors.add(("ECONOMIC", economic_code))

            if programme_original and programme_code not in programme_codes:
                row_errors.add(("PROGRAMME", programme_code))

            if "funding_pairs" in config:
                for code_index, amount_index in config["funding_pairs"]:
                    code = clean_code(cell(row, code_index))
                    value = cell(row, amount_index)

                    if code or value is not None:
                        if code not in funding_codes:
                            row_errors.add(("FUNDING", code))
            else:
                code = clean_code(cell(row, config.get("funding_code")))

                if code not in funding_codes:
                    row_errors.add(("FUNDING", code))

            for error_type, code in row_errors:
                errors[(error_type, code)] += 1
                affected_rows[error_type] += 1
                examples.setdefault(
                    (error_type, code),
                    (sheet_name, row_number)
                )
finally:
    workbook.close()

print("\n2025 CLASSIFICATION VALIDATION REPORT")
print("-------------------------------------")

for (error_type, code), count in sorted(errors.items()):
    sheet_name, row_number = examples[(error_type, code)]
    print(
        error_type, "|", code,
        "| Occurrences:", count,
        "| Example:", sheet_name, "row", row_number
    )

print("\nSUMMARY")
for error_type, count in sorted(affected_rows.items()):
    print(error_type, "error occurrences:", count)

print("READ-ONLY CHECK COMPLETED")
