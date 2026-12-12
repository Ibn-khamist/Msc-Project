from openpyxl import load_workbook
from budget.models import EconomicCode
from imports.management.commands.preview_2026_budget import clean_code, clean_text

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

existing = set(
    EconomicCode.objects.values_list("code", flat=True)
)

workbook = load_workbook(
    path,
    read_only=True,
    data_only=True
)

codes = {}

try:
    sources = [
        ("REV.C", 2, 3, "REVENUE"),
        ("EXP.C", 13, 14, None),
    ]

    for sheet_name, code_col, name_col, category in sources:
        for row in workbook[sheet_name].iter_rows(
            min_row=3, values_only=True
        ):
            code = clean_code(row[code_col] if len(row) > code_col else None)
            name = clean_text(row[name_col] if len(row) > name_col else None)

            if not code or code in existing or len(code) != 8:
                continue

            if not name or name == "#N/A":
                continue

            if category is None:
                if code.startswith("22"):
                    assigned_category = "OVERHEAD"
                elif code.startswith("23"):
                    assigned_category = "CAPITAL_EXPENDITURE"
                else:
                    continue
            else:
                assigned_category = category

            codes[code] = (name, assigned_category)

    targets = {
        "12020448", "12020614", "12020907",
        "22020110", "22020111", "22020112",
        "22020609", "22020614", "22020616",
        "22020618", "22020619", "22020620",
        "22020621", "22020623", "22020624",
        "22020626", "22020627", "22020629",
        "22020630", "22020631", "22020633",
        "22020638", "22020640", "22020641",
        "22020642", "22020644", "22020645",
        "22020648", "22020652", "22020653",
        "22020655", "22020656", "22020657",
        "22020658", "22020659", "22020660",
        "22020661", "22020716", "22020906",
        "22021025", "22050103", "23020145",
    }

    print("2025 ECONOMIC CODE REGISTRATION PREVIEW")
    print("---------------------------------------")

    for code in sorted(targets):
        if code in codes:
            name, category = codes[code]
            print(code, "|", name, "|", category)
        else:
            print(code, "| MISSING FROM LOOKUP")

    print("---------------------------------------")
    print("Expected codes:", len(targets))
    print("Found in reference sheets:", len(targets & codes.keys()))
    print("Missing from reference sheets:", len(targets - codes.keys()))
    print("READ-ONLY PREVIEW COMPLETED")

finally:
    workbook.close()
