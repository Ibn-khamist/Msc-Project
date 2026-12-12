from django.contrib import admin
from .models import (
    FiscalYear,
    MDA,
    EconomicCode,
    Programme,
    FundingSource,
    FinancialRecord
)

admin.site.register(FiscalYear)
admin.site.register(MDA)
admin.site.register(EconomicCode)
admin.site.register(Programme)
admin.site.register(FundingSource)
admin.site.register(FinancialRecord)