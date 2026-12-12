from openpyxl import load_workbook

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

missing_codes = {
    "011100101100",
    "011100300100",
    "011100700100",
    "011102000100",
    "011102000300",
    "011102000400",
    "011102000500",
    "011102000600",
    "012300100500",
    "012300300200",
    "012300300300",
    "023800100200",
}

workbook = load_workbook(path, read_only=True, data_only=True)
sheet = workbook["ADMIN.C"]

found = {}

try:
    for row in sheet.iter_rows(min_row=2, values_only=True):
        if len(row) < 4:
            continue

        code = str(row[2]).strip() if row[2] is not None else ""
        name = str(row[3]).strip() if row[3] is not None else ""

        if code in missing_codes and name:
            found[code] = name
finally:
    workbook.close()

print("\n2025 MISSING MDA CODES AND NAMES")
print("--------------------------------")

for code in sorted(missing_codes):
    print(code, "|", found.get(code, "NAME NOT FOUND"))

print("\nTotal codes:", len(missing_codes))
print("Names identified:", len(found))
