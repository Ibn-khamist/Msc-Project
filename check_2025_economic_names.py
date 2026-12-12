from collections import defaultdict
from openpyxl import load_workbook

from budget.models import EconomicCode
from imports.management.commands.preview_2026_budget import (
    SHEETS, cell, clean_code, clean_text, parse_amount
)

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

existing_codes = set(
    EconomicCode.objects.values_list("code", flat=True)
)

missing = defaultdict(lambda: {"names": set(), "sheets": set()})

workbook = load_workbook(path, read_only=True, data_only=True)

try:
    for sheet_name, config in SHEETS.items():
        sheet = workbook[sheet_name]

        for row in sheet.iter_rows(min_row=2, values_only=True):
            try:
                amount = parse_amount(cell(row, config["amount"]))
            except ValueError:
                continue

            if amount <= 0:
                continue

            code = clean_code(cell(row, config["economic_code"]))

            if code and code not in existing_codes:
                name = clean_text(cell(row, config["economic_name"]))

                if name:
                    missing[code]["names"].add(name)

                missing[code]["sheets"].add(sheet_name)
finally:
    workbook.close()

print("\n2025 MISSING ECONOMIC CODES AND SOURCE DESCRIPTIONS")
print("---------------------------------------------------")

for code, details in sorted(missing.items()):
    print("CODE:", code)
    print("SOURCE NAME:", " | ".join(sorted(details["names"])) or "[MISSING]")
    print("WORKSHEETS:", ", ".join(sorted(details["sheets"])))
    print()

print("TOTAL DISTINCT MISSING CODES:", len(missing))
print("READ-ONLY CHECK COMPLETED")
