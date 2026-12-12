from django.urls import path
from . import views


urlpatterns = [
    # Internal publication management.
    path(
        "publications/",
        views.publication_list,
        name="publication_list",
    ),

    path(
        "publications/create/",
        views.publication_create,
        name="publication_create",
    ),

    path(
        "publications/<int:pk>/documents/<int:document_id>/visibility/",
        views.publication_document_visibility,
        name="publication_document_visibility",
    ),
    path(
        "publications/<int:pk>/documents/upload/",
        views.publication_document_upload,
        name="publication_document_upload",
    ),
    path(
        "publications/<int:pk>/",
        views.publication_detail,
        name="publication_detail",
    ),

    # Publication workflow actions.
    path(
        "publications/<int:pk>/submit/",
        views.publication_submit,
        name="publication_submit",
    ),

    path(
        "publications/<int:pk>/approve/",
        views.publication_approve,
        name="publication_approve",
    ),

    path(
        "publications/<int:pk>/reject/",
        views.publication_reject,
        name="publication_reject",
    ),

    path(
        "publications/<int:pk>/publish/",
        views.publication_publish,
        name="publication_publish",
    ),

    path(
        "publications/<int:pk>/withdraw/",
        views.publication_withdraw,
        name="publication_withdraw",
    ),
    # Public, read-only budget datasets.
    path(
        "public/",
        views.public_publication_list,
        name="public_publication_list",
    ),

    path(
        "public/<int:pk>/",
        views.public_publication_detail,
        name="public_publication_detail",
    ),

    path(
        "public/<int:pk>/documents/<int:document_id>/view/",
        views.public_publication_document_view,
        name="public_publication_document_view",
    ),
    path(
        "public/<int:pk>/documents/<int:document_id>/download/",
        views.public_publication_document_download,
        name="public_publication_document_download",
    ),
    path(
        "public/<int:pk>/download.csv",
        views.public_publication_download,
        name="public_publication_download",
    ),
]