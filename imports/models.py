
from django.db import models
from django.contrib.auth.models import User


class ImportBatch(models.Model):

    SOURCE_TYPES = [
        ('BUDGET', 'Annual Budget'),
        ('MTEF', 'Medium-Term Expenditure Framework'),
    ]

    STATUS_CHOICES = [
        ('UPLOADED', 'Uploaded'),
        ('PROCESSING', 'Processing'),
        ('VALIDATED', 'Validated'),
        ('APPROVED', 'Approved'),
        ('IMPORTED', 'Imported'),
        ('REJECTED', 'Rejected'),
        ('FAILED', 'Failed'),
    ]

    title = models.CharField(max_length=255)

    fiscal_year = models.ForeignKey(
        "budget.FiscalYear",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="import_batches",
    )

    source_type = models.CharField(
        max_length=20,
        choices=SOURCE_TYPES
    )

    file = models.FileField(
        upload_to='imports/%Y/%m/'
    )

    # Identifies the exact original workbook.
    source_sha256 = models.CharField(
        max_length=64,
        blank=True,
        db_index=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='UPLOADED'
    )

    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='uploaded_batches'
    )

    # Source validation statistics.
    total_rows = models.PositiveIntegerField(default=0)
    valid_rows = models.PositiveIntegerField(default=0)
    invalid_rows = models.PositiveIntegerField(default=0)
    duplicate_rows = models.PositiveIntegerField(default=0)
    zero_rows = models.PositiveIntegerField(default=0)
    blank_rows = models.PositiveIntegerField(default=0)

    # Actual database import statistics.
    imported_records = models.PositiveIntegerField(default=0)

    imported_total = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        default=0
    )

    imported_at = models.DateTimeField(
        null=True,
        blank=True
    )

    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.title


class StagingRecord(models.Model):

    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('VALID', 'Valid'),
        ('INVALID', 'Invalid'),
        ('DUPLICATE', 'Duplicate'),
        ('LOADED', 'Loaded'),
    ]

    batch = models.ForeignKey(
        ImportBatch,
        on_delete=models.CASCADE,
        related_name='staging_records'
    )

    # Identifies which Excel worksheet owns this row.
    source_sheet = models.CharField(
        max_length=150,
        default='UNKNOWN'
    )

    row_number = models.PositiveIntegerField()

    raw_data = models.JSONField(default=dict)

    validation_errors = models.JSONField(default=list)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='PENDING'
    )

    class Meta:
        ordering = ['source_sheet', 'row_number']

        constraints = [
            models.UniqueConstraint(
                fields=['batch', 'source_sheet', 'row_number'],
                name='uniq_batch_sheet_source_row'
            )
        ]

    def __str__(self):
        return (
            f"Batch {self.batch_id} - "
            f"{self.source_sheet} - Row {self.row_number}"
        )
