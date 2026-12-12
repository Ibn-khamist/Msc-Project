from django.test import TestCase

# Create your tests here.


class MTEFPublicDocumentTests(TestCase):
    def setUp(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        from django.contrib.auth.models import User
        from .models import MTEFFramework, MTEFDocument

        self.admin = User.objects.create_superuser(
            username="mtefadmin", email="mtefadmin@test.local", password="MTEF-Admin-Password-123!"
        )
        self.framework = MTEFFramework.objects.create(
            title="Zamfara State MTEF 2027-2029",
            start_year=2027,
            end_year=2029,
            status="APPROVED",
            created_by=self.admin,
        )
        self.document = MTEFDocument(
            framework=self.framework,
            title="Public MTEF PDF",
            document_type="SUPPORTING",
            is_public=True,
            uploaded_by=self.admin,
        )
        self.document.file = SimpleUploadedFile("mtef-public.pdf", b"%PDF-1.4 test document", content_type="application/pdf")
        self.document.full_clean()
        self.document.save()

    def test_public_mtef_document_list_displays_approved_period_document(self):
        response = self.client.get("/mtef/public-documents/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Public MTEF PDF")

    def test_public_mtef_document_download_is_available(self):
        from django.urls import reverse
        response = self.client.get(reverse("mtef:public_document_download", kwargs={"document_id": self.document.pk}))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])

    def test_private_document_is_not_listed_publicly(self):
        self.document.is_public = False
        self.document.save(update_fields=["is_public"])
        response = self.client.get("/mtef/public-documents/")
        self.assertNotContains(response, "Public MTEF PDF")
