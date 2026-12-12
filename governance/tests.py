
import csv
from io import StringIO
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.contrib.auth.models import User
from django.utils import timezone

from accounts.models import UserProfile
from budget.models import FiscalYear, FinancialRecord
from governance.models import Publication, AuditLog
from governance.views import calculate_dataset_snapshot


class PublicationWorkflowTests(TestCase):

    def setUp(self):
        # Create the administrator who prepares publications.
        self.admin = User.objects.create_superuser(
            username="testadmin",
            email="testadmin@example.com",
            password="Test-Admin-Password-123!",
        )

        # Create a separate data officer.
        self.data_officer = User.objects.create_user(
            username="testofficer",
            password="Test-Officer-Password-123!",
        )

        UserProfile.objects.create(
            user=self.data_officer,
            role="DATA_OFFICER",
        )

        # Create an independent publication approver.
        self.approver = User.objects.create_user(
            username="testapprover",
            password="Test-Approver-Password-123!",
        )

        UserProfile.objects.create(
            user=self.approver,
            role="APPROVER",
        )

        # Create a temporary fiscal year.
        self.fiscal_year = FiscalYear.objects.create(
            year=2026
        )

        # Create one real database-backed budget record.
        self.record = FinancialRecord.objects.create(
            fiscal_year=self.fiscal_year,
            record_type="APPROVED_BUDGET",
            record_category="PERSONNEL",
            amount=Decimal("1000000.00"),
            fingerprint="a" * 64,
            description="Governance automated test record",
        )

        # Calculate the dataset integrity snapshot.
        snapshot = calculate_dataset_snapshot(self.fiscal_year)

        # Create a published test dataset.
        self.publication = Publication.objects.create(
            fiscal_year=self.fiscal_year,
            title="Test FY 2026 Budget Publication",
            description="Automated publication workflow test.",
            status="PUBLISHED",
            created_by=self.admin,
            approved_by=self.approver,
            published_by=self.approver,
            published_at=timezone.now(),
            record_count=snapshot["record_count"],
            total_amount=snapshot["total_amount"],
            dataset_sha256=snapshot["dataset_sha256"],
        )

        # self.client = self.client_class(
        #     HTTP_HOST="127.0.0.1"
        # )

    # ---------------------------------------------------------
    # PUBLIC ACCESS TESTS
    # ---------------------------------------------------------

    def test_public_register_displays_verified_publication(self):
        response = self.client.get(
            reverse("public_publication_list")
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            self.publication.title,
        )

    def test_public_details_are_accessible_anonymously(self):
        response = self.client.get(
            reverse(
                "public_publication_detail",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertContains(
            response,
            self.publication.title,
        )

    def test_public_csv_download_contains_all_records(self):
        response = self.client.get(
            reverse(
                "public_publication_download",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(response.status_code, 200)

        self.assertIn(
            "text/csv",
            response["Content-Type"],
        )

        csv_content = response.content.decode("utf-8-sig")
        rows = list(csv.reader(StringIO(csv_content)))

        # Exclude the header row.
        self.assertEqual(
            len(rows) - 1,
            self.publication.record_count,
        )

    def test_anonymous_download_is_audited(self):
        self.client.get(
            reverse(
                "public_publication_download",
                kwargs={"pk": self.publication.pk},
            )
        )

        audit = AuditLog.objects.filter(
            action="EXPORT",
            entity="Publication",
            object_id=str(self.publication.pk),
            metadata__public_download=True,
        ).first()

        self.assertIsNotNone(audit)
        self.assertIsNone(audit.user)

    def test_approved_but_unpublished_dataset_is_not_public(self):
        self.publication.status = "APPROVED"
        self.publication.save(update_fields=["status"])

        list_response = self.client.get(
            reverse("public_publication_list")
        )

        detail_response = self.client.get(
            reverse(
                "public_publication_detail",
                kwargs={"pk": self.publication.pk},
            )
        )

        download_response = self.client.get(
            reverse(
                "public_publication_download",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(list_response.status_code, 200)

        self.assertNotContains(
            list_response,
            self.publication.title,
        )

        self.assertEqual(detail_response.status_code, 404)
        self.assertEqual(download_response.status_code, 404)

    # ---------------------------------------------------------
    # DATASET INTEGRITY TESTS
    # ---------------------------------------------------------

    def test_modified_dataset_is_blocked_from_public_access(self):

        # Modify the financial record after publication.
        FinancialRecord.objects.filter(
            pk=self.record.pk
        ).update(
            amount=Decimal("1000000.01")
        )

        list_response = self.client.get(
            reverse("public_publication_list")
        )

        detail_response = self.client.get(
            reverse(
                "public_publication_detail",
                kwargs={"pk": self.publication.pk},
            )
        )

        download_response = self.client.get(
            reverse(
                "public_publication_download",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertNotContains(
            list_response,
            self.publication.title,
        )

        self.assertEqual(detail_response.status_code, 409)
        self.assertEqual(download_response.status_code, 409)

    # ---------------------------------------------------------
    # APPROVAL AND SEPARATION-OF-DUTIES TESTS
    # ---------------------------------------------------------

    def test_submitter_cannot_approve_own_publication(self):

        self.publication.status = "SUBMITTED"
        self.publication.submitted_by = self.admin
        self.publication.submitted_at = timezone.now()
        self.publication.save()

        self.client.force_login(self.admin)

        response = self.client.post(
            reverse(
                "publication_approve",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(response.status_code, 403)

        self.publication.refresh_from_db()

        self.assertEqual(
            self.publication.status,
            "SUBMITTED",
        )

    def test_independent_approver_can_approve_publication(self):

        self.publication.status = "SUBMITTED"
        self.publication.submitted_by = self.data_officer
        self.publication.submitted_at = timezone.now()
        self.publication.save()

        self.client.force_login(self.approver)

        response = self.client.post(
            reverse(
                "publication_approve",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(response.status_code, 302)

        self.publication.refresh_from_db()

        self.assertEqual(
            self.publication.status,
            "APPROVED",
        )

        self.assertEqual(
            self.publication.approved_by_id,
            self.approver.id,
        )

        self.assertTrue(
            AuditLog.objects.filter(
                action="APPROVE",
                entity="Publication",
                object_id=str(self.publication.pk),
                user=self.approver,
            ).exists()
        )

    def test_publication_rejection_requires_a_reason(self):

        self.publication.status = "SUBMITTED"
        self.publication.submitted_by = self.data_officer
        self.publication.submitted_at = timezone.now()
        self.publication.save()

        self.client.force_login(self.approver)

        url = reverse(
            "publication_reject",
            kwargs={"pk": self.publication.pk},
        )

        # First attempt without a reason.
        response = self.client.post(url, {})

        self.assertEqual(response.status_code, 302)

        self.publication.refresh_from_db()

        self.assertEqual(
            self.publication.status,
            "SUBMITTED",
        )

        # Second attempt with a reason.
        response = self.client.post(
            url,
            {"rejection_reason": "Automated test rejection."},
        )

        self.assertEqual(response.status_code, 302)

        self.publication.refresh_from_db()

        self.assertEqual(
            self.publication.status,
            "REJECTED",
        )

        self.assertEqual(
            self.publication.rejection_reason,
            "Automated test rejection.",
        )

    def test_approver_can_publish_approved_dataset(self):

        self.publication.status = "APPROVED"
        self.publication.approved_by = self.approver
        self.publication.approved_at = timezone.now()
        self.publication.save()

        self.client.force_login(self.approver)

        response = self.client.post(
            reverse(
                "publication_publish",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(response.status_code, 302)

        self.publication.refresh_from_db()

        self.assertEqual(
            self.publication.status,
            "PUBLISHED",
        )

        self.assertEqual(
            self.publication.published_by_id,
            self.approver.id,
        )

    def test_approver_can_withdraw_published_dataset(self):

        self.client.force_login(self.approver)

        response = self.client.post(
            reverse(
                "publication_withdraw",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(response.status_code, 302)

        self.publication.refresh_from_db()

        self.assertEqual(
            self.publication.status,
            "WITHDRAWN",
        )

        # Withdrawn datasets must no longer be publicly accessible.
        public_response = self.client.get(
            reverse(
                "public_publication_detail",
                kwargs={"pk": self.publication.pk},
            )
        )

        self.assertEqual(public_response.status_code, 404)


class PublicationDocumentAccessTests(TestCase):
    def setUp(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.admin = User.objects.create_superuser(
            username="docadmin", email="docadmin@test.local", password="Doc-Admin-Password-123!"
        )
        self.approver = User.objects.create_user(
            username="docapprover", password="Doc-Approver-Password-123!"
        )
        UserProfile.objects.create(user=self.approver, role="APPROVER")
        self.fiscal_year = FiscalYear.objects.create(year=2026)
        self.record = FinancialRecord.objects.create(
            fiscal_year=self.fiscal_year,
            record_type="APPROVED_BUDGET",
            record_category="PERSONNEL",
            amount=Decimal("500000.00"),
            fingerprint="b" * 64,
        )
        snapshot = calculate_dataset_snapshot(self.fiscal_year)
        self.publication = Publication.objects.create(
            fiscal_year=self.fiscal_year,
            title="FY2026 Published Budget Documents",
            status="PUBLISHED",
            created_by=self.admin,
            approved_by=self.approver,
            published_by=self.approver,
            published_at=timezone.now(),
            record_count=snapshot["record_count"],
            total_amount=snapshot["total_amount"],
            dataset_sha256=snapshot["dataset_sha256"],
        )

    def test_admin_can_upload_private_publication_pdf(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("publication_document_upload", kwargs={"pk": self.publication.pk}),
            {
                "title": "Official FY2026 PDF",
                "document_type": "APPROVED_BUDGET",
                "file": SimpleUploadedFile("approved-budget.pdf", b"%PDF-1.4 test", content_type="application/pdf"),
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        document = self.publication.documents.get(title="Official FY2026 PDF")
        self.assertFalse(document.is_public)

    def test_public_pdf_download_requires_public_document_flag(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from .models import PublicationDocument

        document = PublicationDocument(
            publication=self.publication,
            title="Public budget PDF",
            document_type="APPROVED_BUDGET",
            is_public=False,
            uploaded_by=self.admin,
        )
        document.file = SimpleUploadedFile("budget.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        document.full_clean()
        document.save()
        url = reverse("public_publication_document_download", kwargs={"pk": self.publication.pk, "document_id": document.pk})
        self.assertEqual(self.client.get(url).status_code, 404)
        document.is_public = True
        document.save(update_fields=["is_public"])
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn("attachment", response["Content-Disposition"])
