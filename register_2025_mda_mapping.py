from django.db import transaction
from budget.models import MDA, FiscalYear, MDAHistoricalCode

namespace = {"__name__": "__mapping_validation__"}

exec(
    compile(
        open("validate_2025_mda_mapping.py", encoding="utf-8-sig").read(),
        "validate_2025_mda_mapping.py",
        "exec"
    ),
    namespace
)

mappings = namespace["mappings"]

if len(mappings) != 12:
    raise ValueError("Expected exactly 12 historical MDA mappings.")

if len({item[0] for item in mappings}) != 12:
    raise ValueError("Duplicate historical codes detected.")

with transaction.atomic():
    fiscal_year = FiscalYear.objects.get(year=2025)

    for old_code, current_code, historical_name in mappings:
        mda = MDA.objects.get(code=current_code)

        if mda.name.strip().casefold() != historical_name.strip().casefold():
            raise ValueError("MDA name mismatch: " + old_code)

        if MDAHistoricalCode.objects.filter(
            fiscal_year=fiscal_year,
            historical_code=old_code
        ).exists():
            raise ValueError("Mapping already exists: " + old_code)

        MDAHistoricalCode.objects.create(
            fiscal_year=fiscal_year,
            mda=mda,
            historical_code=old_code,
            historical_name=historical_name
        )

    count = MDAHistoricalCode.objects.filter(
        fiscal_year=fiscal_year
    ).count()

    if count != 12:
        raise ValueError("Unexpected mapping count: " + str(count))

print("\n2025 HISTORICAL MDA MAPPINGS SAVED")
print("----------------------------------")
print("Fiscal Year:", fiscal_year.year)
print("Mappings Registered:", count)
print("Existing MDA codes were not modified.")
print("Financial records were not modified.")
