from django.db import transaction
from budget.models import EconomicCode
from openpyxl import load_workbook
from imports.management.commands.preview_2026_budget import clean_code, clean_text

path = r"data\source\Zamfara State 2025 Approved Original Budget.xlsx"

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

workbook = load_workbook(path, read_only=True, data_only=True)
codes = {}

try:
    for sheet_name, code_col, name_col, category in [
        ("REV.C", 2, 3, "REVENUE"),
        ("EXP.C", 13, 14, None),
    ]:
        for row in workbook[sheet_name].iter_rows(
            min_row=3, values_only=True
        ):
            code = clean_code(row[code_col] if len(row) > code_col else None)

            if code not in targets:
                continue

            name = clean_text(
                row[name_col] if len(row) > name_col else None
            )

            if category is None:
                if code.startswith("22"):
                    assigned_category = "OVERHEAD"
                elif code.startswith("23"):
                    assigned_category = "CAPITAL_EXPENDITURE"
                else:
                    raise ValueError(f"Unexpected economic code: {code}")
            else:
                assigned_category = category

            if not name or name == "#N/A":
                raise ValueError(f"Missing description: {code}")

            entry = (name, assigned_category)

            if code in codes and codes[code] != entry:
                raise ValueError(f"Conflicting reference: {code}")

            codes[code] = entry

finally:
    workbook.close()

if set(codes) != targets:
    raise ValueError(
        f"Reference verification failed: {sorted(targets - set(codes))}"
    )

print("2025 ECONOMIC CODE REGISTRATION")
print("--------------------------------")

with transaction.atomic():
    created = 0
    existing = 0

    for code in sorted(targets):
        name, category = codes[code]

        obj, was_created = EconomicCode.objects.get_or_create(
            code=code,
            defaults={
                "name": name,
                "category": category,
            }
        )

        if not was_created:
            if obj.name != name or obj.category != category:
                raise ValueError(
                    f"Existing code conflicts with 2025 reference: {code}"
                )
            existing += 1
        else:
            created += 1
            print("REGISTERED:", code, "|", name, "|", category)

    print("--------------------------------")
    print("New codes registered:", created)
    print("Already registered:", existing)
    print("TOTAL ECONOMIC CODES:", EconomicCode.objects.count())
    print("REGISTRATION COMPLETED SUCCESSFULLY")
