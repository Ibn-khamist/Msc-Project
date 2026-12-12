from accounts.models import UserProfile


INTERNAL_ROLES = {"ADMIN", "DATA_OFFICER", "ANALYST", "APPROVER"}
REPORT_ROLES = {"ADMIN", "ANALYST", "APPROVER"}
PUBLICATION_ROLES = {"ADMIN", "DATA_OFFICER", "APPROVER"}
AUDIT_ROLES = {"ADMIN", "APPROVER"}


def workspace_permissions(request):
    """Expose role-aware navigation flags to all authenticated templates."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return {}

    if user.is_superuser:
        role = "ADMIN"
    else:
        try:
            role = user.profile.role
        except UserProfile.DoesNotExist:
            role = None

    return {
        "workspace_role": role,
        "can_view_workspace_data": role in INTERNAL_ROLES,
        "can_view_import_batches": role in {"ADMIN", "DATA_OFFICER", "APPROVER"},
        "can_manage_imports": role in {"ADMIN", "DATA_OFFICER"},
        "can_view_financial_records": role in INTERNAL_ROLES,
        "can_view_mda_directory": role in INTERNAL_ROLES,
        "can_view_fiscal_years": role in INTERNAL_ROLES,
        "can_view_reports": role in REPORT_ROLES,
        "can_manage_publications": role in PUBLICATION_ROLES,
        "can_view_audit_logs": role in AUDIT_ROLES,
        "can_manage_users": role == "ADMIN",
        "can_access_admin": bool(user.is_staff or user.is_superuser),
    }
