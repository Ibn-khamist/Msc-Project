from budget.models import MDA, FiscalYear, MDAHistoricalCode

mappings = [
    ("011100101100", "055400300100", "GOVERNMENT ENTERPRISES AND EMPOWERMENT PROGRAMME (GEEP)"),
    ("011100300100", "025300300100", "ZAMFARA GEOGRAPHIC INFORMATION SYSTEM (ZAGIS)"),
    ("011100700100", "025300200100", "OFFICE OF THE SURVEYOR GENERAL"),
    ("011102000100", "055400100100", "HUMANITARIAN AND RELIEF MATTERS"),
    ("011102000300", "055400200100", "NATIONAL SOCIAL INVESTMENT PROGRAMME (N-SIP)"),
    ("011102000400", "055400400100", "ZAMFARA EMERGENCY MANAGEMENT AGENCY"),
    ("011102000500", "055400500100", "HOME-GROWN SCHOOL FEEDING PROGRAMME"),
    ("011102000600", "055400100200", "ZAMFARA STATE CASH TRANSFER UNIT"),
    ("012300100500", "012300500100", "HISTORY BUREAU"),
    ("012300300200", "012300700100", "ZAMFARA STATE TELEVISION SERVICES"),
    ("012300300300", "012300600100", "ZAMFARA STATE GOLD CITY FM RADIO"),
    ("023800100200", "023800300100", "SUSTAINABLE DEVELOPMENT GOALS"),
]

print("\n2025 HISTORICAL MDA MAPPING VALIDATION")
print("--------------------------------------")

valid = 0
errors = 0

for old_code, current_code, historical_name in mappings:
    mda = MDA.objects.filter(code=current_code).first()

    if mda is None:
        print("ERROR:", old_code, "| Current MDA not found:", current_code)
        errors += 1
        continue

    if mda.name.strip().casefold() != historical_name.strip().casefold():
        print("ERROR:", old_code, "| MDA name mismatch:", mda.name)
        errors += 1
        continue

    if MDAHistoricalCode.objects.filter(
        fiscal_year__year=2025,
        historical_code=old_code
    ).exists():
        print("ERROR:", old_code, "| Historical mapping already exists")
        errors += 1
        continue

    print("VALID:", old_code, "->", current_code, "|", historical_name)
    valid += 1

print("\nVALID MAPPINGS:", valid)
print("ERRORS:", errors)
print("READ-ONLY VALIDATION COMPLETED")
