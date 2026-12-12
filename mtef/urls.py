from django.urls import path

from . import views

app_name = "mtef"

urlpatterns = [
    path("public-documents/", views.public_mtef_documents, name="public_documents"),
    path("public-documents/<int:document_id>/download/", views.public_mtef_document_download, name="public_document_download"),
    path("framework/<int:framework_id>/documents/upload/", views.upload_mtef_document, name="upload_document"),
    path("framework/<int:framework_id>/documents/<int:document_id>/visibility/", views.mtef_document_visibility, name="document_visibility"),
    path(
        "",
        views.mtef_dashboard,
        name="dashboard",
    ),
    path(
        "create/",
        views.create_framework,
        name="create_framework",
    ),
    path("framework/<int:pk>/", views.framework_detail, name="framework_detail"),

    path(
        "framework/<int:framework_id>/assumptions/add/",
        views.create_macroeconomic_assumption,
        name="create_macroeconomic_assumption",
    ),
]


# STEP 257: Additional MTEF planning modules
from .remaining_urls import urlpatterns as remaining_urlpatterns
urlpatterns += remaining_urlpatterns
