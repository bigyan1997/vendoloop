"""Stopping bots on public forms (signup, login, resend, password reset, Google start).

1. Cloudflare Turnstile: the page runs an invisible check and sends us a token; we ask
   Cloudflare whether it's genuine. Fails closed: if Cloudflare can't be reached, or no
   secret is configured, the request is refused.
2. Honeypot: a hidden form field ("website") real people never see. Bots fill it in.
"""

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings

from common.errors import DomainError

logger = logging.getLogger(__name__)

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
HONEYPOT_FIELD = "website"


class BotCheckFailed(DomainError):
    status_code = 400
    code = "bot_check_failed"
    default_message = "We couldn't confirm you're a person. Please refresh the page and try again."


def _siteverify(secret: str, token: str, ip: str | None) -> dict:
    data = {"secret": secret, "response": token}
    if ip:
        data["remoteip"] = ip
    request = urllib.request.Request(
        SITEVERIFY_URL, data=urllib.parse.urlencode(data).encode(), method="POST"
    )
    # Safe: fixed https URL.
    with urllib.request.urlopen(request, timeout=5) as response:  # nosec B310
        return json.load(response)


def verify_turnstile(token: str | None, ip: str | None) -> None:
    secret = settings.TURNSTILE_SECRET_KEY
    if not secret or not token:
        raise BotCheckFailed()
    try:
        result = _siteverify(secret, token, ip)
    except (OSError, ValueError):
        logger.warning("Turnstile verification unavailable")
        raise BotCheckFailed() from None
    if not result.get("success"):
        raise BotCheckFailed()


def is_honeypot_filled(data) -> bool:
    return bool(str(data.get(HONEYPOT_FIELD, "")).strip())
