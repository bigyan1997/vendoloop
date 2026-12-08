"""Rate limits for sign-in endpoints. Rates live in settings.THROTTLE_RATES.

Two kinds: per IP address (stops one machine hammering us) and per email address
(stops a botnet guessing one person's password from many IPs).
"""

import hashlib

from django.conf import settings
from rest_framework.throttling import SimpleRateThrottle


class _SettingsRateThrottle(SimpleRateThrottle):
    """Every rate limit in the project comes from here."""

    def get_rate(self):
        return settings.THROTTLE_RATES[self.scope]

    def allow_request(self, request, view):
        # Off only in local development (settings/dev.py). Production forces it on.
        if not settings.RATE_LIMITS_ENABLED:
            return True
        return super().allow_request(request, view)


class LoginIPThrottle(_SettingsRateThrottle):
    scope = "login_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginEmailThrottle(_SettingsRateThrottle):
    scope = "login_email"

    def get_cache_key(self, request, view):
        email = str(request.data.get("email", "")).strip().lower()
        if not email:
            return None
        # Hash so raw email addresses never sit in the cache table.
        ident = hashlib.sha256(email.encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}


class RefreshIPThrottle(LoginIPThrottle):
    scope = "refresh_ip"


class SignupIPThrottle(LoginIPThrottle):
    scope = "signup_ip"


class SignupEmailThrottle(LoginEmailThrottle):
    scope = "signup_email"


class ResendIPThrottle(LoginIPThrottle):
    scope = "resend_ip"


class ResendEmailThrottle(LoginEmailThrottle):
    scope = "resend_email"


class AdminResetUserThrottle(_SettingsRateThrottle):
    """Per admin: stops the "send reset link" button being used to flood someone's inbox."""

    scope = "admin_reset_user"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class ApplyUserThrottle(_SettingsRateThrottle):
    scope = "apply_user"

    def get_cache_key(self, request, view):
        if not request.user.is_authenticated:
            return None
        return self.cache_format % {"scope": self.scope, "ident": request.user.pk}


class GoogleIPThrottle(LoginIPThrottle):
    scope = "google_ip"


class InviteIPThrottle(LoginIPThrottle):
    scope = "invite_ip"


class ResetIPThrottle(LoginIPThrottle):
    scope = "reset_ip"


class ResetEmailThrottle(LoginEmailThrottle):
    scope = "reset_email"


class PasswordChangeUserThrottle(ApplyUserThrottle):
    scope = "password_change_user"


class TwoFactorIPThrottle(LoginIPThrottle):
    scope = "two_factor_ip"


class TwoFactorUserThrottle(ApplyUserThrottle):
    scope = "two_factor_user"


class PasswordCheckIPThrottle(LoginIPThrottle):
    """The live "has this password leaked?" check while someone types."""

    scope = "password_check_ip"
