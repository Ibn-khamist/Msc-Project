from collections import defaultdict
from openpyxl import load_workbook

from budget.models import EconomicCode
from imports.management.commands.preview_2026_budget import (
    SHEETS, cell, clean_code, clean_text, parse_amount
)

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

existing = set(
    EconomicCode.objects.values_list("code", flat=True)
)

missing = defaultdict(lambda: {"categories": set(), "names": set()})

workbook = load_workbook(path, read_only=True, data_only=True)

try:
    for sheet_name, config in SHEETS.items():
        for row in workbook[sheet_name].iter_rows(
            min_row=2, values_only=True
        ):
            try:
                amount = parse_amount(cell(row, config["amount"]))
            except ValueError:
                continue

            if amount <= 0:
                continue

            code = clean_code(cell(row, config["economic_code"]))

            if code and code not in existing:
                missing[code]["categories"].add(config["category"])
                missing[code]["names"].add(
                    clean_text(cell(row, config["economic_name"]))
                )
finally:
    workbook.close()

conflicts = 0

print("2025 ECONOMIC CODE CATEGORY VALIDATION")
print("--------------------------------------")

for code, details in sorted(missing.items()):
    categories = sorted(details["categories"])
    names = sorted(details["names"])

    status = "VALID" if len(categories) == 1 and len(names) == 1 and names[0] else "REVIEW"

    if status == "REVIEW":
        conflicts += 1

    print(code, "|", ", ".join(categories), "|", status)

print("--------------------------------------")
print("Missing economic codes:", len(missing))
print("Codes requiring review:", conflicts)
print("READ-ONLY VALIDATION COMPLETED")
