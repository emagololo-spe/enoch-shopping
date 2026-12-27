"""ETG-only authentication form and login view.

ETG staff use the group workspace sign-in. Marketplace customers and sellers
must continue using the Enock Shopping sign-in.
"""
from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.urls import reverse_lazy


User = get_user_model()


class ETGStaffAuthenticationForm(AuthenticationForm):
    """Accept a username or email, but authenticate active staff accounts only."""

    def clean(self):
        username = self.cleaned_data.get("username", "").strip()
        if username and "@" in username:
            account = User.objects.filter(email__iexact=username).only("username").first()
            if account:
                self.cleaned_data["username"] = account.get_username()
        return super().clean()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise forms.ValidationError(
                "This account is not authorised for the ETG Group Workspace.",
                code="etg_staff_required",
            )


class ETGStaffLoginView(LoginView):
    """Separate ETG sign-in page; session remains scoped to the ETG host."""
    template_name = "storefront/etg_login.html"
    authentication_form = ETGStaffAuthenticationForm
    redirect_authenticated_user = False
    next_page = reverse_lazy("storefront:etg_dashboard")
