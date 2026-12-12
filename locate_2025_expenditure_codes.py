from openpyxl import load_workbook

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

targets = {"22020620", "23020145"}

workbook = load_workbook(
    path,
    read_only=True,
    data_only=True
)

try:
    sheet = workbook["EXP.C"]

    print("SEARCHING EXP.C FOR ECONOMIC CODES")
    print("----------------------------------")

    found = set()

    for row_number, row in enumerate(
        sheet.iter_rows(values_only=True),
        start=1
    ):
        for column_number, value in enumerate(row, start=1):
            if value is None:
                continue

            code = str(value).strip()

            if code.endswith(".0"):
                code = code[:-2]

            if code in targets:
                found.add(code)

                print("\nFOUND CODE:", code)
                print("ROW:", row_number)
                print("COLUMN:", column_number)

                print("NON-EMPTY CELLS IN SAME ROW:")

                for index, item in enumerate(row, start=1):
                    if item is not None:
                        print(
                            "Column", index,
                            "|", str(item)[:100]
                        )

    for code in sorted(targets - found):
        print("\nNOT FOUND:", code)

finally:
    workbook.close()

print("\nREAD-ONLY CHECK COMPLETED")
