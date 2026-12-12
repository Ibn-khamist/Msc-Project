
from django.db import models
from django.db.models import Q
from django.contrib.auth.models import User


class AuditLog(models.Model):
    ACTION_CHOICES = [
        ('LOGIN', 'Login'),
        ('LOGOUT', 'Logout'),
        ('CREATE', 'Create'),
        ('UPDATE', 'Update'),
        ('DELETE', 'Delete'),
        ('IMPORT', 'Import'),
        ('VALIDATE', 'Validate'),
        ('APPROVE', 'Approve'),
        ('REJECT', 'Reject'),
        ('EXPORT', 'Export'),
        ('SUBMIT', 'Submit for Publication'),
        ('PUBLISH', 'Publish Dataset'),
        ('WITHDRAW', 'Withdraw Publication'),
    ]

    user = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    action = models.CharField(
        max_length=20,
        choices=ACTION_CHOICES
    )

    entity = models.CharField(max_length=100, blank=True)
    object_id = models.CharField(max_length=100, blank=True)
    description = models.TextField()

    ip_address = models.GenericIPAddressField(
        null=True,
        blank=True
    )

    metadata = models.JSONField(default=dict, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.action} - {self.created_at}"


class Publication(models.Model):
    """
    Controls the approval and public release of an annual budget dataset.
    Budget approval and publication approval are separate processes.
    """

    STATUS_CHOICES = [
        ('DRAFT', 'Draft'),
        ('SUBMITTED', 'Submitted for Approval'),
        ('APPROVED', 'Approved for Publication'),
        ('PUBLISHED', 'Published'),
        ('REJECTED', 'Rejected'),
        ('WITHDRAWN', 'Withdrawn'),
    ]

    fiscal_year = models.ForeignKey(
        'budget.FiscalYear',
        on_delete=models.PROTECT,
        related_name='publications'
    )

    title = models.CharField(max_length=255)

    description = models.TextField(blank=True)

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='DRAFT',
        db_index=True
    )

    # Users responsible for each stage of publication.
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        related_name='created_publications'
    )

    submitted_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='submitted_publications'
    )

    approved_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='approved_publications'
    )

    published_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='published_publications'
    )

    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    rejection_reason = models.TextField(blank=True)

    # Dataset statistics captured during submission.
    record_count = models.PositiveIntegerField(default=0)

    total_amount = models.DecimalField(
        max_digits=20,
        decimal_places=2,
        default=0
    )

    # Used to verify the dataset has not changed unexpectedly.
    dataset_sha256 = models.CharField(
        max_length=64,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

        constraints = [
            models.UniqueConstraint(
                fields=['fiscal_year'],
                condition=Q(
                    status__in=[
                        'DRAFT',
                        'SUBMITTED',
                        'APPROVED',
                        'PUBLISHED',
                    ]
                ),
                name='uniq_active_publication_per_year'
            )
        ]

    def __str__(self):
        return f"{self.title} - {self.fiscal_year.year}"


class PublicationDocument(models.Model):
    """One or more official PDF documents attached to a budget publication."""

    class DocumentType(models.TextChoices):
        APPROVED_BUDGET = "APPROVED_BUDGET", "Approved Budget"
        REVISED_BUDGET = "REVISED_BUDGET", "Revised Budget"
        SUPPORTING = "SUPPORTING", "Supporting Document"

    publication = models.ForeignKey(
        Publication,
        on_delete=models.CASCADE,
        related_name="documents",
    )
    title = models.CharField(max_length=255)
    document_type = models.CharField(
        max_length=24,
        choices=DocumentType.choices,
        default=DocumentType.APPROVED_BUDGET,
    )
    file = models.FileField(upload_to="publication_documents/%Y/%m/")
    is_public = models.BooleanField(default=False)
    uploaded_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="uploaded_budget_publication_documents",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.title} - FY{self.publication.fiscal_year.year}"

    def clean(self):
        super().clean()
        if self.file and self.file.name:
            suffix = self.file.name.rsplit(".", 1)[-1].lower() if "." in self.file.name else ""
            if suffix != "pdf":
                raise ValidationError({"file": "Only PDF documents can be attached to a budget publication."})
