from collections import defaultdict
from openpyxl import load_workbook
from budget.models import MDA

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

# Worksheet name and Admin Code column index.
# Python starts counting columns from zero.
sheets = {
    "1. Rec Revenue": 0,          # Column A
    "2. Personnel": 0,            # Column A
    "3. Overhead": 0,             # Column A
    "4. Capital Expenditure": 5,  # Column F
    "5. Capital Receipts": 2,     # Column C
}

existing_codes = set(
    MDA.objects.values_list("code", flat=True)
)

missing = defaultdict(set)

workbook = load_workbook(
    path,
    read_only=True,
    data_only=True
)

try:
    for sheet_name, column_index in sheets.items():
        sheet = workbook[sheet_name]

        for row in sheet.iter_rows(
            min_row=2,
            values_only=True
        ):
            if len(row) <= column_index:
                continue

            value = row[column_index]

            if value is None:
                continue

            code = str(value).strip()

            if code and code not in existing_codes:
                missing[code].add(sheet_name)

finally:
    workbook.close()

print("\nMISSING 2025 MDA CODES")
print("----------------------")
print("Total unique missing codes:", len(missing))

for code, sheet_names in sorted(missing.items()):
    print(
        code,
        "|",
        ", ".join(sorted(sheet_names))
    )