from django.db import models


class FiscalYear(models.Model):
    year = models.PositiveIntegerField(unique=True)
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(null=True, blank=True)

    def __str__(self):
        return str(self.year)


class MDA(models.Model):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.code} - {self.name}"
class MDAHistoricalCode(models.Model):
    fiscal_year = models.ForeignKey(
        FiscalYear,
        on_delete=models.PROTECT,
        related_name="historical_mda_codes"
    )

    mda = models.ForeignKey(
        MDA,
        on_delete=models.PROTECT,
        related_name="historical_codes"
    )

    historical_code = models.CharField(
        max_length=50
    )

    historical_name = models.CharField(
        max_length=255
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["fiscal_year", "historical_code"],
                name="unique_mda_historical_code_per_year"
            )
        ]

    def __str__(self):
        return (
            f"{self.fiscal_year.year} - "
            f"{self.historical_code} - "
            f"{self.mda.name}"
        )

class EconomicCode(models.Model):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return f"{self.code} - {self.name}"


class Programme(models.Model):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)

    def __str__(self):
        return f"{self.code} - {self.name}"


class FundingSource(models.Model):
    code = models.CharField(max_length=50, unique=True)
    name = models.CharField(max_length=255)

    def __str__(self):
        return f"{self.code} - {self.name}"


class FinancialRecord(models.Model):

    RECORD_TYPES = [
        ('APPROVED_BUDGET', 'Approved Budget'),
        ('PROPOSED_BUDGET', 'Proposed Budget'),
        ('REVISED_BUDGET', 'Revised Budget'),
        ('ACTUAL_REVENUE', 'Actual Revenue'),
        ('ACTUAL_EXPENDITURE', 'Actual Expenditure'),
        ('MTEF_PROJECTION', 'MTEF Projection'),
    ]

    CATEGORY_CHOICES = [
        ('REVENUE', 'Recurrent Revenue'),
        ('PERSONNEL', 'Personnel Expenditure'),
        ('OVERHEAD', 'Overhead Expenditure'),
        ('CAPITAL_EXPENDITURE', 'Capital Expenditure'),
        ('CAPITAL_RECEIPTS', 'Capital Receipts'),
    ]

    fiscal_year = models.ForeignKey(
        FiscalYear,
        on_delete=models.PROTECT,
        related_name='financial_records'
    )

    mda = models.ForeignKey(
        MDA,
        on_delete=models.PROTECT,
        related_name='financial_records',
        null=True,
        blank=True
    )

    economic_code = models.ForeignKey(
        EconomicCode,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    programme = models.ForeignKey(
        Programme,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    funding_source = models.ForeignKey(
        FundingSource,
        on_delete=models.PROTECT,
        null=True,
        blank=True
    )

    record_type = models.CharField(
        max_length=30,
        choices=RECORD_TYPES
    )

    record_category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default='REVENUE'
    )

    source_description = models.TextField(blank=True)

    amount = models.DecimalField(
        max_digits=20,
        decimal_places=2
    )

    description = models.TextField(blank=True)

    source_file = models.CharField(max_length=255, blank=True)
    source_sheet = models.CharField(max_length=150, blank=True)
    source_row = models.PositiveIntegerField(null=True, blank=True)

    fingerprint = models.CharField(
        max_length=64,
        unique=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['fiscal_year__year', 'mda__name']
        indexes = [
            models.Index(fields=['record_type', 'fiscal_year']),
            models.Index(fields=['mda', 'fiscal_year']),
        ]

    def __str__(self):
        return (
            f"{self.get_record_type_display()} - "
            f"{self.fiscal_year.year} - ₦{self.amount:,.2f}"
        )