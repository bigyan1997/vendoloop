"""Forgotten passwords and password changes.

Reset links use Django's built-in tokens: they're tied to the user's current password hash
and last sign-in, so they stop working as soon as the password changes or the person signs in,
and expire after PASSWORD_RESET_TIMEOUT (1 hour). Nothing about them is stored.

Any password change signs the person out everywhere else and emails them.
"""

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode

from common.errors import DomainError
from tenants.selectors import tenant_url

from . import audit, emails
from .models import User, normalise_email
from .services import _release_unverified_applications
from .sessions import sign_out_everywhere


class ResetLinkInvalid(DomainError):
    code = "reset_link_invalid"
    default_message = "This reset link is invalid, has expired or has already been used."


class WrongCurrentPassword(DomainError):
    code = "wrong_current_password"
    default_message = "Your current password isn't right."


class NoPasswordYet(DomainError):
    code = "no_password_yet"
    default_message = (
        "You sign in with Google, so there's no password to change. "
        'Use "Forgot password" to set one.'
    )


def request_reset(request, *, email: str) -> None:
    """Always looks the same to the caller, whether or not the email has a login."""
    user = User.objects.filter(email=normalise_email(email), is_active=True).first()
    if user is None:
        return
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    path = f"/reset-password#uid={uid}&token={token}"
    link = tenant_url(request.tenant, path) if request.tenant else settings.PLATFORM_URL + path
    audit.record("password.reset_requested", tenant=request.tenant, actor=user, request=request)
    emails.password_reset(user, link)


class NotACustomerContact(DomainError):
    code = "not_a_contact"
    default_message = "That email isn't one of this customer's logins."


def send_reset_for_customer_contact(request, customer, *, email: str) -> None:
    """The wholesaler sends a reset link to someone who orders for one of its customers (they
    phoned in). The team never sees or sets the password; the person chooses it."""
    from .models import Membership

    membership = (
        Membership.objects.for_tenant(customer.tenant)
        .filter(customer=customer, is_active=True, user__email=normalise_email(email))
        .select_related("user")
        .first()
    )
    if membership is None or not membership.user.is_active:
        raise NotACustomerContact()
    user = membership.user
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    link = tenant_url(customer.tenant, f"/reset-password#uid={uid}&token={token}")
    audit.record(
        "password.reset_sent_by_admin", tenant=customer.tenant, actor=request.user,
        target=customer, request=request, email=user.email,
    )  # fmt: skip
    emails.password_reset(user, link)


def _user_from_uid(uid: str) -> User | None:
    try:
        pk = int(force_str(urlsafe_base64_decode(uid)))
    except (TypeError, ValueError, OverflowError):
        return None
    return User.objects.filter(pk=pk, is_active=True).first()


@transaction.atomic
def confirm_reset(request, *, uid: str, token: str, new_password: str) -> User:
    user = _user_from_uid(uid)
    if user is None or not default_token_generator.check_token(user, token):
        raise ResetLinkInvalid()
    validate_password(new_password, user=user)
    user.set_password(new_password)
    if not user.email_verified:
        user.email_verified_at = timezone.now()  # the link proves they own the email
    user.save(update_fields=["password", "email_verified_at"])
    _release_unverified_applications(user)
    sign_out_everywhere(user)
    audit.record("password.reset", tenant=request.tenant, actor=user, request=request)
    ip = audit.client_ip(request)
    transaction.on_commit(lambda: emails.password_changed(user, ip))
    return user


def change(request, *, current_password: str, new_password: str) -> User:
    # Checked outside the transaction so a failed attempt's audit entry is kept.
    user = User.objects.get(pk=request.user.pk)
    if not user.has_usable_password():
        raise NoPasswordYet()
    if not user.check_password(current_password):
        audit.record("password.change_failed", tenant=request.tenant, actor=user, request=request)
        raise WrongCurrentPassword()
    return _set_new_password(request, user.pk, new_password)


@transaction.atomic
def _set_new_password(request, user_pk: int, new_password: str) -> User:
    user = User.objects.select_for_update().get(pk=user_pk)
    validate_password(new_password, user=user)
    user.set_password(new_password)
    user.save(update_fields=["password"])
    sign_out_everywhere(user)  # including this device; the view signs it back in
    audit.record("password.changed", tenant=request.tenant, actor=user, request=request)
    ip = audit.client_ip(request)
    transaction.on_commit(lambda: emails.password_changed(user, ip))
    return user
