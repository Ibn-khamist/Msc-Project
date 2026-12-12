
from django.urls import path

from . import remaining_views

urlpatterns = [
    path(
        "framework/<int:pk>/revenue/add/",
        remaining_views.add_revenue_projection,
        name="remaining_add_revenue",
    ),
    path(
        "framework/<int:pk>/ceilings/add/",
        remaining_views.add_expenditure_ceiling,
        name="remaining_add_ceiling",
    ),
    path(
        "framework/<int:pk>/fiscal-summary/",
        remaining_views.fiscal_summary,
        name="remaining_fiscal_summary",
    ),
    path(
        "framework/<int:pk>/fiscal-summary/export/",
        remaining_views.export_fiscal_summary,
        name="remaining_export_summary",
    ),
]

# Official MTEF source mapping and review workspace.
from . import official_schedule_views
urlpatterns += [
    path(
        "framework/<int:pk>/official-schedules/",
        official_schedule_views.official_schedule_review,
        name="official_schedule_review",
    ),
]


# PUBLIC MTEF SOURCE ARCHIVE ROUTE
from . import public_archive_views
urlpatterns += [
    path("public/", public_archive_views.public_mtef_source_archive, name="public_source_archive"),
]

# PUBLIC_MTEF_BUDGET_PDF_DOWNLOAD_ROUTE
from . import public_pdf_catalog
urlpatterns += [
    path(
        "public/pdf/<str:source_type>/<int:object_id>/<str:file_field_name>/download/",
        public_pdf_catalog.download_public_pdf,
        name="public_pdf_download",
    ),
]


# PUBLIC_MTEF_SOURCE_DOCUMENT_DOWNLOAD_ROUTE_V1
from . import public_mtef_documents
urlpatterns += [
    path(
        "public/source/<int:framework_id>/<str:source_key>/download/",
        public_mtef_documents.download_public_mtef_source,
        name="public_mtef_source_download",
    ),
]
