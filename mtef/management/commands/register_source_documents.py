from pathlib import Path

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from governance.models import AuditLog, Publication, PublicationDocument
from governance.views import calculate_dataset_snapshot
from budget.models import FiscalYear
from mtef.models import MTEFDocument, MTEFFramework


class Command(BaseCommand):
    help = "Register the MTEF source documents supplied with this project as private draft documents."

    DOCUMENTS = [
        (2025, 2027, "Zamfara State 2025-2027 EFU-FSP-BPS Template.xlsx", "2025–2027 EFU-FSP-BPS Excel Template", "EFU_FSP_BPS"),
        (2025, 2027, "Zamfara_State_Government_EFU-FSP-BPS_for_2025_-_2027 18.12.2024.docx", "Zamfara State EFU-FSP-BPS 2025–2027 Supporting Document", "SUPPORTING"),
        (2026, 2028, "ZAMFARA STATE 2026-2028 AB4-C EFU-FSP-BPS _ UPDATED COPY.xlsx", "2026–2028 EFU-FSP-BPS Updated Excel Workbook", "EFU_FSP_BPS"),
        (2026, 2028, "Zamfara State Government EFU-FSP-BPS FOR 2026-2028 UPDATED.docx", "Zamfara State EFU-FSP-BPS 2026–2028 Supporting Document", "SUPPORTING"),
    ]

    def add_arguments(self, parser):
        parser.add_argument("--actor", required=True, help="Active administrator username.")

    def handle(self, *args, **options):
        User = get_user_model()
        actor = User.objects.filter(username=options["actor"], is_active=True).first()
        if actor is None:
            raise CommandError("The actor must be an active system administrator.")
        try:
            actor_role = actor.profile.role
        except Exception:
            actor_role = None
        if not (actor.is_superuser or actor_role == "ADMIN"):
            raise CommandError("The actor must be an active system administrator.")

        source_dir = Path(settings.BASE_DIR) / "data" / "source" / "mtef_documents"
        if not source_dir.is_dir():
            raise CommandError(f"MTEF source document folder not found: {source_dir}")

        frameworks = {}
        for start_year, end_year in [(2025, 2027), (2026, 2028)]:
            title = f"Zamfara State Medium-Term Expenditure Framework (MTEF) {start_year}-{end_year}"
            framework, created = MTEFFramework.objects.get_or_create(
                start_year=start_year,
                end_year=end_year,
                defaults={"title": title, "created_by": actor, "status": "DRAFT"},
            )
            frameworks[(start_year, end_year)] = framework
            self.stdout.write(f"{'Created' if created else 'Found'} MTEF period: {framework}")

        added = 0
        missing = []
        for start_year, end_year, filename, title, document_type in self.DOCUMENTS:
            source_path = source_dir / filename
            if not source_path.is_file():
                missing.append(filename)
                continue
            framework = frameworks[(start_year, end_year)]
            if MTEFDocument.objects.filter(framework=framework, title=title).exists():
                self.stdout.write(f"Already registered: {title}")
                continue
            document = MTEFDocument(
                framework=framework,
                title=title,
                description="Source document supplied with the project. It is private pending administrative review.",
                document_type=document_type,
                is_public=False,
                uploaded_by=actor,
            )
            with source_path.open("rb") as source:
                document.file.save(source_path.name, File(source), save=False)
            document.full_clean()
            document.save()
            AuditLog.objects.create(
                user=actor, action="CREATE", entity="MTEFDocument",
                object_id=str(document.pk),
                description=f"Registered source MTEF document '{document.title}' for {start_year}-{end_year}.",
                metadata={"framework_id": framework.pk, "document_id": document.pk, "is_public": False},
            )
            added += 1
            self.stdout.write(self.style.SUCCESS(f"Registered: {title}"))

        # Register the supplied annual budget PDFs. FY2025 is attached to a
        # draft publication so the normal publication workflow must approve it.
        # FY2026 is attached to the already-published FY2026 dataset.
        pdf_documents = [
            (2025, "Zamfara State Approved 2025 Budget.pdf", "Zamfara State Approved Budget 2025", "APPROVED_BUDGET", False),
            (2025, "Zamfara State 2025 Approved Budget Revised.pdf", "Zamfara State Revised Approved Budget 2025", "REVISED_BUDGET", False),
            (2026, "Zamfara State 2026 Approved Budget Final.pdf", "Zamfara State Approved Budget 2026", "APPROVED_BUDGET", True),
        ]
        publication_count = 0
        for year, filename, title, document_type, make_public in pdf_documents:
            source_path = Path(settings.BASE_DIR) / "data" / "source" / "publication_pdfs" / filename
            if not source_path.is_file():
                missing.append(filename)
                continue
            fiscal_year = FiscalYear.objects.filter(year=year).first()
            if fiscal_year is None:
                self.stdout.write(self.style.WARNING(f"FY{year} is not registered; skipped {filename}."))
                continue
            publication = Publication.objects.filter(fiscal_year=fiscal_year).exclude(status="WITHDRAWN").first()
            if publication is None and year == 2025:
                snapshot = calculate_dataset_snapshot(fiscal_year)
                if snapshot["record_count"] == 0:
                    self.stdout.write(self.style.WARNING("FY2025 has no approved-budget records; skipped its PDF publication."))
                    continue
                publication = Publication.objects.create(
                    fiscal_year=fiscal_year,
                    title="Zamfara State FY 2025 Approved Budget",
                    description="Draft publication record for the supplied FY2025 approved and revised budget documents.",
                    status="DRAFT",
                    created_by=actor,
                    record_count=snapshot["record_count"],
                    total_amount=snapshot["total_amount"],
                    dataset_sha256=snapshot["dataset_sha256"],
                )
                self.stdout.write("Created a draft FY2025 publication for independent review.")
            if publication is None:
                self.stdout.write(self.style.WARNING(f"No publication record exists for FY{year}; skipped {filename}."))
                continue
            if PublicationDocument.objects.filter(publication=publication, title=title).exists():
                self.stdout.write(f"Already registered: {title}")
                continue
            document = PublicationDocument(
                publication=publication,
                title=title,
                document_type=document_type,
                is_public=bool(make_public and publication.status == "PUBLISHED"),
                uploaded_by=actor,
            )
            with source_path.open("rb") as source:
                document.file.save(source_path.name, File(source), save=False)
            document.full_clean()
            document.save()
            AuditLog.objects.create(
                user=actor, action="CREATE", entity="PublicationDocument",
                object_id=str(document.pk),
                description=f"Registered source PDF '{title}' for FY{year} publication.",
                metadata={"publication_id": publication.pk, "document_id": document.pk, "fiscal_year": year, "is_public": document.is_public},
            )
            publication_count += 1
            self.stdout.write(self.style.SUCCESS(f"Registered: {title}"))

        if missing:
            self.stdout.write(self.style.WARNING("Missing source files: " + ", ".join(missing)))
        self.stdout.write(self.style.SUCCESS(f"Document registration complete. New MTEF documents: {added}; budget publication PDFs: {publication_count}."))
        self.stdout.write("FY2025 publication documents remain private in a draft publication. The FY2026 PDF is public only because it is attached to the existing published FY2026 dataset.")
