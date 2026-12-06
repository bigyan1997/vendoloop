"""Writes and business actions. Other apps may call these."""

from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login

from common.errors import DomainError

from . import audit, emails
from .models import LoginSession, User
from .sessions import is_known_device, start_session


class InvalidCredentials(DomainError):
    status_code = 401
    code = "invalid_credentials"
    # Same message whether the email exists or not, so it can't be used to find accounts.
    default_message = "Email or password is incorrect."


class EmailNotVerified(DomainError):
    status_code = 403
    code = "email_not_verified"
    default_message = "Please confirm your email address first. Check your inbox for the link."


def log_in(request, *, email: str, password: str, device_id: str) -> tuple[User, LoginSession]:
    """Check the password and start a session. Raises InvalidCredentials / EmailNotVerified."""
    tenant = request.tenant
    # Django's backend also runs the password hasher for unknown emails, so the response
    # takes the same time either way (no timing leak).
    user = authenticate(request, email=email, password=password)
    if user is None:
        audit.record("login.failed", tenant=tenant, request=request, email=email.strip().lower())
        raise InvalidCredentials()
    if not user.email_verified:
        raise EmailNotVerified()

    known_device = is_known_device(user, device_id)
    had_sessions = user.login_sessions.exists()
    session = start_session(
        user,
        tenant,
        device_id=device_id,
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
        ip=audit.client_ip(request),
    )
    update_last_login(None, user)
    audit.record("login.succeeded", tenant=tenant, actor=user, target=session, request=request)
    if had_sessions and not known_device:
        emails.new_sign_in(user, session, site_name=tenant.name if tenant else "Vendoloop")
    return user, session
