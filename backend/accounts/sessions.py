"""Issuing, rotating and revoking login tokens.

- Access token: 10 minutes, kept in the browser's memory, sent as "Authorization: Bearer".
- Refresh token: 14 days, in an httpOnly cookie. Every use swaps it for a new one and
  cancels the old one (rotation). Both carry tenant_id, ver (token_version) and sid.
- If an already-cancelled refresh token turns up again after a short grace period, someone
  may have stolen it, so the person is signed out everywhere.
"""

import hashlib
import secrets
from datetime import timedelta

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework_simplejwt.exceptions import TokenBackendError, TokenError
from rest_framework_simplejwt.settings import api_settings
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from common.errors import DomainError

from .models import LoginSession, User

# Two tabs refreshing at the same moment both send the same token; the loser isn't a thief.
REUSE_GRACE = timedelta(seconds=30)


class SessionInvalid(DomainError):
    status_code = 401
    code = "session_invalid"
    default_message = "Please sign in again."


def hash_device_id(device_id: str) -> str:
    return hashlib.sha256(device_id.encode()).hexdigest()


def new_device_id() -> str:
    return secrets.token_urlsafe(32)


def start_session(user, tenant, *, device_id, user_agent, ip) -> LoginSession:
    return LoginSession.objects.create(
        user=user,
        tenant=tenant,
        device_id_hash=hash_device_id(device_id),
        user_agent=user_agent[:300],
        ip_address=ip,
    )


def is_known_device(user, device_id: str | None) -> bool:
    if not device_id:
        return False
    return LoginSession.objects.filter(user=user, device_id_hash=hash_device_id(device_id)).exists()


def issue_tokens(user, tenant, session: LoginSession) -> tuple[str, str]:
    refresh = RefreshToken.for_user(user)
    refresh["tenant_id"] = tenant.id if tenant else None
    refresh["ver"] = user.token_version
    refresh["sid"] = session.id
    return str(refresh.access_token), str(refresh)


def _payload_or_none(raw: str) -> dict | None:
    """Checks signature and expiry, but not the blacklist (we handle that ourselves)."""
    try:
        payload = token_backend.decode(raw, verify=True)
    except TokenBackendError:
        return None
    if payload.get("token_type") != "refresh":
        return None
    return payload


def rotate(raw: str | None, tenant) -> tuple[User, str, str]:
    """Swap a refresh token for a new pair. Raises SessionInvalid if anything is off.

    Not one big transaction on purpose: when a stolen token is detected, the
    sign-out-everywhere must be saved even though we then refuse the request.
    """
    payload = _payload_or_none(raw or "")
    if payload is None:
        raise SessionInvalid()

    user = User.objects.filter(pk=payload[api_settings.USER_ID_CLAIM], is_active=True).first()
    if user is None:
        raise SessionInvalid()

    already_used = BlacklistedToken.objects.filter(token__jti=payload["jti"]).first()
    if already_used is not None:
        if timezone.now() - already_used.blacklisted_at > REUSE_GRACE:
            sign_out_everywhere(user)  # possible stolen token: protect the account
        raise SessionInvalid()

    return _rotate_checked(raw, payload, user, tenant)


@transaction.atomic
def _rotate_checked(raw: str, payload: dict, user, tenant) -> tuple[User, str, str]:
    session = LoginSession.objects.filter(pk=payload.get("sid"), user=user).first()
    if (
        payload.get("tenant_id") != (tenant.id if tenant else None)
        or payload.get("ver") != user.token_version
        or session is None
        or not session.is_active
    ):
        raise SessionInvalid()

    try:
        RefreshToken(raw).blacklist()
    except TokenError as error:
        raise SessionInvalid() from error
    LoginSession.objects.filter(pk=session.pk).update(last_used_at=timezone.now())
    access, refresh = issue_tokens(user, tenant, session)
    return user, access, refresh


def end_session(raw: str | None) -> None:
    """Sign out this device: cancel its refresh token and close its session."""
    payload = _payload_or_none(raw or "")
    if payload is None:
        return
    try:
        RefreshToken(raw).blacklist()
    except TokenError:
        pass
    LoginSession.objects.filter(pk=payload.get("sid"), revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )


@transaction.atomic
def sign_out_everywhere(user) -> None:
    """Every token this person holds stops working immediately."""
    User.objects.filter(pk=user.pk).update(token_version=F("token_version") + 1)
    user.refresh_from_db(fields=["token_version"])
    LoginSession.objects.filter(user=user, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
    for outstanding in OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True):
        BlacklistedToken.objects.get_or_create(token=outstanding)


def revoke_session(session: LoginSession) -> None:
    """Sign out one device: its refresh token stops working (access token lasts <= 10 min)."""
    LoginSession.objects.filter(pk=session.pk, revoked_at__isnull=True).update(
        revoked_at=timezone.now()
    )
