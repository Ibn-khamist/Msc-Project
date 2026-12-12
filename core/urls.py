from django.urls import path

from . import views
from . import workspace_views
from imports import upload_views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("imports/", workspace_views.import_batch_list, name="import_batch_list"),
    path("imports/upload/", upload_views.budget_upload, name="budget_upload"),
    path("imports/<int:pk>/source/", upload_views.download_import_source, name="download_import_source"),
    path("imports/<int:pk>/approve/", upload_views.approve_budget_batch, name="approve_budget_batch"),
    path("imports/<int:pk>/import/", upload_views.import_approved_budget_batch, name="import_approved_budget_batch"),
    path("imports/<int:pk>/", workspace_views.import_batch_detail, name="import_batch_detail"),
    path("financial-records/", workspace_views.financial_record_list, name="financial_record_list"),
    path("mdas/", workspace_views.mda_directory, name="mda_directory"),
    path("mdas/<int:mda_id>/", views.mda_detail, name="mda_detail"),
    path("fiscal-years/", workspace_views.fiscal_year_list, name="fiscal_year_list"),
path(
    "fiscal-years/add/",
    workspace_views.fiscal_year_create,
    name="fiscal_year_create",
),
    path("audit-logs/", workspace_views.audit_log_list, name="audit_log_list"),
    path("users/", workspace_views.user_management, name="user_management"),
]
