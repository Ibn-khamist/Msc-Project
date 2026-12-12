from django.conf import settings
from django.db import models


class MTEFOfficialScheduleLine(models.Model):
    """A source-traceable line extracted from an official EFU-FSP-BPS workbook."""

    class ReviewStatus(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        VERIFIED = "VERIFIED", "Reviewed / acknowledged"
        REJECTED = "REJECTED", "Rejected from projection import"

    framework = models.ForeignKey(
        "mtef.MTEFFramework",
        on_delete=models.CASCADE,
        related_name="official_schedule_lines",
    )
    fiscal_year = models.PositiveIntegerField()
    source_fingerprint = models.CharField(max_length=64)
    line_type = models.CharField(max_length=32, db_index=True)
    section = models.CharField(max_length=120, blank=True)
    item_label = models.CharField(max_length=255, blank=True)
    sector_name = models.CharField(max_length=255, blank=True)
    amount = models.DecimalField(max_digits=24, decimal_places=2, null=True, blank=True)
    raw_value = models.TextField(blank=True)
    unit = models.CharField(max_length=40, blank=True)
    share = models.DecimalField(max_digits=16, decimal_places=8, null=True, blank=True)
    source_file = models.CharField(max_length=255, blank=True)
    source_sheet = models.CharField(max_length=180, blank=True)
    source_cell = models.CharField(max_length=50, blank=True)
    share_cell = models.CharField(max_length=50, blank=True)
    is_aggregate = models.BooleanField(default=False)
    requires_review = models.BooleanField(default=False)
    review_note = models.TextField(blank=True)
    review_status = models.CharField(
        max_length=16,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
        db_index=True,
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_mtef_source_lines",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewer_notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["framework__start_year", "fiscal_year", "line_type", "item_label", "sector_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["framework", "fiscal_year", "source_fingerprint"],
                name="unique_mtef_official_source_line",
            )
        ]
        indexes = [
            models.Index(fields=["framework", "fiscal_year", "line_type"], name="mtef_o_src_year_type_idx"),
            models.Index(fields=["framework", "review_status"], name="mtef_o_src_review_idx"),
        ]

    def __str__(self):
        label = self.sector_name or self.item_label or self.section or self.line_type
        return f"{self.fiscal_year} — {label}"


class MTEFOfficialMappingRule(models.Model):
    """A reviewed mapping from an official source label to an existing MDA/code."""

    class MappingType(models.TextChoices):
        REVENUE_CODE = "REVENUE_CODE", "Revenue economic code"
        SECTOR_MDA = "SECTOR_MDA", "Sector / MDA"

    class Status(models.TextChoices):
        SUGGESTED = "SUGGESTED", "Suggested — not yet confirmed"
        CONFIRMED = "CONFIRMED", "Confirmed by administrator"

    framework = models.ForeignKey(
        "mtef.MTEFFramework",
        on_delete=models.CASCADE,
        related_name="official_mapping_rules",
    )
    mapping_type = models.CharField(max_length=20, choices=MappingType.choices)
    source_label = models.CharField(max_length=255)
    mda = models.ForeignKey(
        "budget.MDA",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mtef_official_mapping_rules",
    )
    economic_code = models.ForeignKey(
        "budget.EconomicCode",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mtef_official_mapping_rules",
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.SUGGESTED, db_index=True)
    suggestion_reason = models.CharField(max_length=255, blank=True)
    notes = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_mtef_mapping_rules",
    )
    confirmed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="confirmed_mtef_mapping_rules",
    )
    confirmed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["mapping_type", "source_label"]
        constraints = [
            models.UniqueConstraint(
                fields=["framework", "mapping_type", "source_label"],
                name="unique_mtef_official_mapping_rule",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(mapping_type="SECTOR_MDA", mda__isnull=False, economic_code__isnull=True)
                    | models.Q(mapping_type="REVENUE_CODE", economic_code__isnull=False, mda__isnull=True)
                ),
                name="mtef_official_mapping_target_matches_type",
            ),
        ]

    def __str__(self):
        target = self.mda or self.economic_code or "Unmapped"
        return f"{self.source_label} → {target}"


class MTEFOfficialReviewFlag(models.Model):
    """Auditable acknowledgement/resolution of an official-source quality issue."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged — source limitation retained"
        RESOLVED = "RESOLVED", "Resolved with corrected source"

    framework = models.ForeignKey(
        "mtef.MTEFFramework",
        on_delete=models.CASCADE,
        related_name="official_review_flags",
    )
    source_key = models.CharField(max_length=64)
    category = models.CharField(max_length=60, default="SOURCE_QUALITY")
    description = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    resolution_note = models.TextField(blank=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_mtef_source_flags",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["status", "category", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["framework", "source_key"],
                name="unique_mtef_official_review_flag",
            )
        ]

    def __str__(self):
        return f"{self.framework.start_year}-{self.framework.end_year}: {self.description[:80]}"
