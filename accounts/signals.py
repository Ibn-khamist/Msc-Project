from django.contrib.auth.signals import user_logged_in, user_logged_out
from django.dispatch import receiver

from governance.models import AuditLog


def request_ip_address(request):
    """Return the direct client IP supplied by the HTTP server, if available."""
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR") or None


@receiver(user_logged_in, dispatch_uid="mtef_audit_user_login")
def audit_user_login(sender, request, user, **kwargs):
    AuditLog.objects.create(
        user=user,
        action="LOGIN",
        entity="User",
        object_id=str(user.pk),
        description=f"User {user.username} signed in.",
        ip_address=request_ip_address(request),
        metadata={"username": user.username},
    )


@receiver(user_logged_out, dispatch_uid="mtef_audit_user_logout")
def audit_user_logout(sender, request, user, **kwargs):
    if user is None or not getattr(user, "is_authenticated", False):
        return

    AuditLog.objects.create(
        user=user,
        action="LOGOUT",
        entity="User",
        object_id=str(user.pk),
        description=f"User {user.username} signed out.",
        ip_address=request_ip_address(request),
        metadata={"username": user.username},
    )
