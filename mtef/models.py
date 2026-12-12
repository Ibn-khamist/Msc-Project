from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class MTEFFramework(models.Model):
    """A rolling three-year Medium-Term Expenditure Framework."""

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        UNDER_REVIEW = "UNDER_REVIEW", "Under Review"
        APPROVED = "APPROVED", "Approved"
        ARCHIVED = "ARCHIVED", "Archived"

    title = models.CharField(max_length=250)

    start_year = models.PositiveIntegerField()
    end_year = models.PositiveIntegerField()

    fiscal_strategy = models.TextField(blank=True)
    government_priorities = models.TextField(blank=True)
    fiscal_risks = models.TextField(blank=True)
    notes = models.TextField(blank=True)


    # Source-traceable official EFU-FSP-BPS extraction data.
    official_source_data = models.JSONField(default=dict, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.DRAFT,
    )

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_mtef_frameworks",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_year", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["start_year", "end_year"],
                name="unique_mtef_planning_period",
            )
        ]

    def clean(self):
        super().clean()

        if (
            self.start_year is not None
            and self.end_year is not None
            and self.end_year != self.start_year + 2
        ):
            raise ValidationError({
                "end_year": (
                    "The MTEF planning period must cover "
                    "three consecutive fiscal years."
                )
            })

    def __str__(self):
        return f"{self.title} ({self.start_year}-{self.end_year})"


class MacroeconomicAssumption(models.Model):
    """Annual economic assumptions within an MTEF framework."""

    framework = models.ForeignKey(
        MTEFFramework,
        on_delete=models.CASCADE,
        related_name="macroeconomic_assumptions",
    )

    fiscal_year = models.PositiveIntegerField()

    gdp_growth_rate = models.DecimalField(
        max_digits=8,
        decimal_places=3,
        null=True,
        blank=True,
    )

    inflation_rate = models.DecimalField(
        max_digits=8,
        decimal_places=3,
        null=True,
        blank=True,
    )

    exchange_rate = models.DecimalField(
        max_digits=14,
        decimal_places=4,
        null=True,
        blank=True,
    )

    crude_oil_price = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        null=True,
        blank=True,
    )

    oil_production = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        null=True,
        blank=True,
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["framework", "fiscal_year"]

        constraints = [
            models.UniqueConstraint(
                fields=["framework", "fiscal_year"],
                name="unique_mtef_macro_year",
            )
        ]

    def clean(self):
        super().clean()

        # Validate both saved and unsaved framework instances.
        framework = self.__dict__.get("_framework_for_validation")

        if framework is None:
            try:
                framework = self.framework
            except (
                MTEFFramework.DoesNotExist,
                AttributeError,
            ):
                framework = None

        if framework is not None and self.fiscal_year is not None:
            if not (
                framework.start_year
                <= self.fiscal_year
                <= framework.end_year
            ):
                raise ValidationError({
                    "fiscal_year": (
                        "Fiscal year must fall within "
                        "the MTEF planning period."
                    )
                })

        for field in (
            "exchange_rate",
            "crude_oil_price",
            "oil_production",
        ):
            value = getattr(self, field)

            if value is not None and value < 0:
                raise ValidationError({
                    field: "Value cannot be negative."
                })

    def __str__(self):
        return (
            f"{self.framework.start_year}-"
            f"{self.framework.end_year}: "
            f"{self.fiscal_year} Assumptions"
        )


class MTEFRevenueProjection(models.Model):
    """Annual revenue projections within a three-year MTEF."""

    class RevenueCategory(models.TextChoices):
        IGR = "IGR", "Internally Generated Revenue"
        FAAC = "FAAC", "Federation Account"
        VAT = "VAT", "Value Added Tax"
        GRANTS = "GRANTS", "Grants"
        CAPITAL = "CAPITAL", "Capital Receipts"
        OTHER = "OTHER", "Other Revenue"

    framework = models.ForeignKey(
        MTEFFramework,
        on_delete=models.CASCADE,
        related_name="revenue_projections",
    )

    fiscal_year = models.PositiveIntegerField()

    economic_code = models.ForeignKey(
        "budget.EconomicCode",
        on_delete=models.PROTECT,
        related_name="mtef_revenue_projections",
    )

    revenue_category = models.CharField(
        max_length=20,
        choices=RevenueCategory.choices,
    )

    projected_amount = models.DecimalField(
        max_digits=22,
        decimal_places=2,
        default=0,
    )

    assumptions = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [
            "framework",
            "fiscal_year",
            "revenue_category",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "framework",
                    "fiscal_year",
                    "economic_code",
                    "revenue_category",
                ],
                name="unique_mtef_revenue_projection",
            )
        ]

    def clean(self):
        super().clean()

        try:
            framework = self.framework
        except (
            MTEFFramework.DoesNotExist,
            AttributeError,
        ):
            framework = None

        if framework is not None and self.fiscal_year is not None:
            if not (
                framework.start_year
                <= self.fiscal_year
                <= framework.end_year
            ):
                raise ValidationError({
                    "fiscal_year": (
                        "Fiscal year must fall within "
                        "the MTEF planning period."
                    )
                })

        if (
            self.projected_amount is not None
            and self.projected_amount < 0
        ):
            raise ValidationError({
                "projected_amount": (
                    "Projected revenue cannot be negative."
                )
            })

    def __str__(self):
        return (
            f"{self.fiscal_year} - "
            f"{self.get_revenue_category_display()} - "
            f"?{self.projected_amount:,.2f}"
        )


class MTEFExpenditureCeiling(models.Model):
    """Annual MDA expenditure ceilings within a three-year MTEF."""

    class ExpenditureCategory(models.TextChoices):
        PERSONNEL = "PERSONNEL", "Personnel Expenditure"
        OVERHEAD = "OVERHEAD", "Overhead Expenditure"
        CAPITAL = "CAPITAL", "Capital Expenditure"

    framework = models.ForeignKey(
        MTEFFramework,
        on_delete=models.CASCADE,
        related_name="expenditure_ceilings",
    )

    fiscal_year = models.PositiveIntegerField()

    mda = models.ForeignKey(
        "budget.MDA",
        on_delete=models.PROTECT,
        related_name="mtef_expenditure_ceilings",
    )

    expenditure_category = models.CharField(
        max_length=20,
        choices=ExpenditureCategory.choices,
    )

    ceiling_amount = models.DecimalField(
        max_digits=22,
        decimal_places=2,
        default=0,
    )

    justification = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [
            "framework",
            "fiscal_year",
            "mda",
            "expenditure_category",
        ]

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "framework",
                    "fiscal_year",
                    "mda",
                    "expenditure_category",
                ],
                name="unique_mtef_expenditure_ceiling",
            )
        ]

    def clean(self):
        super().clean()

        try:
            framework = self.framework
        except (
            MTEFFramework.DoesNotExist,
            AttributeError,
        ):
            framework = None

        if framework is not None and self.fiscal_year is not None:
            if not (
                framework.start_year
                <= self.fiscal_year
                <= framework.end_year
            ):
                raise ValidationError({
                    "fiscal_year": (
                        "Fiscal year must fall within "
                        "the MTEF planning period."
                    )
                })

        if (
            self.ceiling_amount is not None
            and self.ceiling_amount < 0
        ):
            raise ValidationError({
                "ceiling_amount": (
                    "Expenditure ceiling cannot be negative."
                )
            })

    def __str__(self):
        return (
            f"{self.fiscal_year} - "
            f"{self.mda.name} - "
            f"{self.get_expenditure_category_display()} - "
            f"?{self.ceiling_amount:,.2f}"
        )


class MTEFDocument(models.Model):
    """Source and publication documents attached to an MTEF planning period."""

    class DocumentType(models.TextChoices):
        FRAMEWORK = "FRAMEWORK", "MTEF Framework"
        EFU_FSP_BPS = "EFU_FSP_BPS", "EFU-FSP-BPS Document"
        SUPPORTING = "SUPPORTING", "Supporting Document"

    framework = models.ForeignKey(
        MTEFFramework,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    document_type = models.CharField(
        max_length=20,
        choices=DocumentType.choices,
        default=DocumentType.SUPPORTING,
    )
    file = models.FileField(upload_to="mtef_documents/%Y/%m/")
    is_public = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_mtef_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} ({self.framework.start_year}-{self.framework.end_year})"

    def clean(self):
        super().clean()
        if self.file and self.file.name:
            suffix = self.file.name.rsplit(".", 1)[-1].lower() if "." in self.file.name else ""
            if suffix not in {"pdf", "xlsx", "xls", "docx", "doc"}:
                raise ValidationError({"file": "Upload a PDF, Excel workbook or Word document."})

# Final source-traceable MTEF schedules and review workflow.
from .official_mtef_models import (
    MTEFOfficialScheduleLine,
    MTEFOfficialMappingRule,
    MTEFOfficialReviewFlag,
)
