from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from governance.models import AuditLog
from accounts.models import UserProfile


class AuthenticationAuditTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="auth_audit_user",
            password="Auth-Audit-Test-Password-2026!",
        )

    def test_successful_login_is_recorded(self):
        response = self.client.post(
            reverse("login"),
            {
                "username": "auth_audit_user",
                "password": "Auth-Audit-Test-Password-2026!",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AuditLog.objects.filter(
                user=self.user,
                action="LOGIN",
                entity="User",
                object_id=str(self.user.pk),
            ).exists()
        )

    def test_successful_logout_is_recorded(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("logout"))

        self.assertEqual(response.status_code, 302)
        self.assertTrue(
            AuditLog.objects.filter(
                user=self.user,
                action="LOGOUT",
                entity="User",
                object_id=str(self.user.pk),
            ).exists()
        )

    def test_get_request_does_not_log_user_out(self):
        self.client.force_login(self.user)

        self.client.get(reverse("logout"))

        self.assertEqual(
            self.client.session.get("_auth_user_id"),
            str(self.user.pk),
        )
        self.assertFalse(
            AuditLog.objects.filter(user=self.user, action="LOGOUT").exists()
        )

    def test_public_role_login_redirects_to_public_budget_portal(self):
        UserProfile.objects.create(user=self.user, role="PUBLIC")

        response = self.client.post(
            reverse("login"),
            {
                "username": "auth_audit_user",
                "password": "Auth-Audit-Test-Password-2026!",
            },
        )

        self.assertRedirects(
            response,
            reverse("public_publication_list"),
            fetch_redirect_response=False,
        )
