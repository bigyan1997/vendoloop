"""Two-factor for Vendoloop's own Django admin (/django-admin/), used by platform staff only.

The admin sign-in form asks for an authenticator code as well as email and password, and
the admin refuses anyone whose two-factor isn't set up. Set it up with:
    python manage.py setup_two_factor you@vendoloop.com.au
"""

from django import forms
from django.contrib import admin
from django.contrib.admin.forms import AdminAuthenticationForm

from . import two_factor


class TwoFactorAdminAuthenticationForm(AdminAuthenticationForm):
    otp_code = forms.CharField(
        label="Authenticator code",
        max_length=20,
        widget=forms.TextInput(attrs={"autocomplete": "one-time-code", "inputmode": "numeric"}),
    )

    def clean(self):
        cleaned = super().clean()  # email + password + is_staff
        user = self.get_user()
        if user is None:
            return cleaned
        if not two_factor.is_enabled(user):
            raise forms.ValidationError(
                "Set up two-factor sign-in first: python manage.py setup_two_factor <email>",
                code="two_factor_setup_required",
            )
        try:
            two_factor.verify(user, cleaned.get("otp_code", ""))
        except two_factor.TwoFactorError as error:
            raise forms.ValidationError(error.message, code="two_factor_invalid") from error
        return cleaned


def _has_permission(request):
    user = request.user
    return user.is_active and user.is_staff and two_factor.is_enabled(user)


def install() -> None:
    admin.site.login_form = TwoFactorAdminAuthenticationForm
    # Django's own login page doesn't draw extra fields; this one adds the code box.
    admin.site.login_template = "accounts/admin/login.html"
    admin.site.has_permission = _has_permission
    admin.site.site_header = "Vendoloop platform admin"
