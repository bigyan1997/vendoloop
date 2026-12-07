"""Two-factor sign-in with an authenticator app (TOTP, RFC 6238), plus backup codes.

- Required for wholesaler owners and staff and for Vendoloop platform staff; optional for cafés.
- Codes: 6 digits, 30-second steps, one step of clock drift allowed either way.
- A code can't be used twice (we remember the last step used).
- The secret is stored encrypted (common/crypto.py).
- 10 backup codes, each usable once, stored only as SHA-256 hashes.
Built with Python's standard library (hmac, hashlib, base64, struct).
"""

import base64
import hashlib
import hmac
import secrets
import struct
import time
import urllib.parse

import qrcode
from django.db import transaction
from django.utils import timezone
from qrcode.image.svg import SvgPathImage

from common import crypto
from common.errors import DomainError

from .models import ADMIN_ROLES, BackupCode, TwoFactorDevice, User

DIGITS = 6
STEP_SECONDS = 30
DRIFT_STEPS = 1
BACKUP_CODE_COUNT = 10
ISSUER = "Vendoloop"


class TwoFactorError(DomainError):
    code = "two_factor_invalid"
    default_message = "That code isn't right. Check your authenticator app and try again."


class TwoFactorAlreadyOn(DomainError):
    code = "two_factor_already_on"
    default_message = "Two-factor sign-in is already on."


class TwoFactorRequiredForRole(DomainError):
    status_code = 403
    code = "two_factor_required_for_role"
    default_message = "Two-factor sign-in is required for your role, so it can't be turned off."


# --- TOTP maths -------------------------------------------------------------------------------


def new_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode()


def code_at(secret: str, step: int) -> str:
    key = base64.b32decode(secret)
    digest = hmac.new(key, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    number = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(number % 10**DIGITS).zfill(DIGITS)


def current_step(now: float | None = None) -> int:
    return int((now if now is not None else time.time()) // STEP_SECONDS)


def matching_step(secret: str, code: str, now: float | None = None) -> int | None:
    """The time step this code belongs to (allowing a little clock drift), or None."""
    code = (code or "").replace(" ", "")
    if not (code.isdigit() and len(code) == DIGITS):
        return None
    step = current_step(now)
    for candidate in range(step - DRIFT_STEPS, step + DRIFT_STEPS + 1):
        if hmac.compare_digest(code_at(secret, candidate), code):
            return candidate
    return None


def otpauth_uri(secret: str, email: str) -> str:
    label = urllib.parse.quote(f"{ISSUER}:{email}")
    query = urllib.parse.urlencode(
        {"secret": secret, "issuer": ISSUER, "digits": DIGITS, "period": STEP_SECONDS}
    )
    return f"otpauth://totp/{label}?{query}"


# --- Who needs it -------------------------------------------------------------------------------


def is_required(user: User) -> bool:
    return user.is_staff or user.memberships.filter(role__in=ADMIN_ROLES, is_active=True).exists()


def confirmed_device(user: User) -> TwoFactorDevice | None:
    return TwoFactorDevice.objects.filter(user=user, confirmed_at__isnull=False).first()


def is_enabled(user: User) -> bool:
    return confirmed_device(user) is not None


# --- Setting up and checking ----------------------------------------------------------------


def qr_code_data_uri(uri: str) -> str:
    """The otpauth link as a QR code: an SVG data URI for an <img>, so it can't run anything.
    Drawn on our server (the secret never goes to a third-party QR service)."""
    image = qrcode.make(uri, image_factory=SvgPathImage, box_size=10, border=2)
    svg = image.to_string()
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


def start_setup(user: User) -> tuple[str, str]:
    """A fresh secret for the person to add to their app. Returns (secret, otpauth URI)."""
    if is_enabled(user):
        raise TwoFactorAlreadyOn()
    secret = new_secret()
    TwoFactorDevice.objects.update_or_create(
        user=user,
        defaults={"secret_encrypted": crypto.encrypt(secret), "confirmed_at": None, "last_step": 0},
    )
    return secret, otpauth_uri(secret, user.email)


def _hash_backup(code: str) -> str:
    return hashlib.sha256(code.replace("-", "").replace(" ", "").lower().encode()).hexdigest()


def new_backup_codes(user: User) -> list[str]:
    """Replace any old backup codes. Shown to the person once; we keep only hashes."""
    BackupCode.objects.filter(user=user).delete()
    codes = []
    for _ in range(BACKUP_CODE_COUNT):
        raw = secrets.token_hex(5)  # 10 hex characters
        codes.append(f"{raw[:5]}-{raw[5:]}")
        BackupCode.objects.create(user=user, code_hash=_hash_backup(raw))
    return codes


@transaction.atomic
def confirm_setup(user: User, code: str) -> list[str]:
    device = TwoFactorDevice.objects.select_for_update().filter(user=user).first()
    if device is None or device.confirmed_at is not None:
        raise TwoFactorError("Start setting up two-factor sign-in first.")
    step = matching_step(crypto.decrypt(device.secret_encrypted), code)
    if step is None:
        raise TwoFactorError()
    device.confirmed_at = timezone.now()
    device.last_step = step
    device.save(update_fields=["confirmed_at", "last_step"])
    return new_backup_codes(user)


@transaction.atomic
def verify(user: User, code: str) -> str:
    """Check an app code or a backup code. Returns "app" or "backup". Raises if wrong.

    Each app code works once (replays are refused); each backup code works once.
    """
    device = (
        TwoFactorDevice.objects.select_for_update()
        .filter(user=user, confirmed_at__isnull=False)
        .first()
    )
    if device is None:
        raise TwoFactorError()
    step = matching_step(crypto.decrypt(device.secret_encrypted), code)
    if step is not None:
        if step <= device.last_step:
            raise TwoFactorError("That code was already used. Wait for the next one.")
        device.last_step = step
        device.save(update_fields=["last_step"])
        return "app"
    backup = (
        BackupCode.objects.select_for_update()
        .filter(user=user, code_hash=_hash_backup(code or ""), used_at=None)
        .first()
    )
    if backup is None:
        raise TwoFactorError()
    backup.used_at = timezone.now()
    backup.save(update_fields=["used_at"])
    return "backup"


@transaction.atomic
def disable(user: User) -> None:
    if is_required(user):
        raise TwoFactorRequiredForRole()
    TwoFactorDevice.objects.filter(user=user).delete()
    BackupCode.objects.filter(user=user).delete()


def backup_codes_left(user: User) -> int:
    return BackupCode.objects.filter(user=user, used_at=None).count()
