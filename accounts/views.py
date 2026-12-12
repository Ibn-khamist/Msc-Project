from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView
from django.shortcuts import redirect
from django.urls import reverse

from accounts.models import UserProfile


class RoleAwareLoginView(LoginView):
    """Send public-viewer accounts to the read-only public budget portal."""
    template_name = "accounts/login.html"
    redirect_authenticated_user = True

    def get_success_url(self):
        user = self.request.user
        if not user.is_superuser:
            try:
                role = user.profile.role
            except UserProfile.DoesNotExist:
                role = None

            if role == "PUBLIC":
                return reverse("public_publication_list")

        return super().get_success_url()


@login_required
def logout_view(request):
    if request.method == "POST":
        logout(request)

    return redirect("login")
