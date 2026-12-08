"""Refuse passwords that appear in known data breaches (Have I Been Pwned).

Privacy: only the first 5 characters of the password's SHA-1 hash leave our server
("k-anonymity"). The service returns every breached hash starting with those 5 characters,
and we check the rest locally. The password itself is never sent anywhere.

If the service can't be reached, the password is allowed (the other rules still apply),
so an outage at HIBP never stops people signing up.
"""

import hashlib
import logging
import urllib.request

from django.core.cache import cache
from django.core.exceptions import ValidationError

logger = logging.getLogger(__name__)

RANGE_URL = "https://api.pwnedpasswords.com/range/{prefix}"
RANGE_CACHE_SECONDS = 24 * 60 * 60


def _fetch_range(prefix: str) -> str:
    request = urllib.request.Request(
        RANGE_URL.format(prefix=prefix),
        headers={"Add-Padding": "true", "User-Agent": "password-breach-check"},
    )
    # Safe: fixed https URL.
    with urllib.request.urlopen(request, timeout=3) as response:  # nosec B310
        return response.read().decode()


def breached_suffixes(prefix: str) -> dict[str, int] | None:
    """Every breached hash starting with these 5 hex characters, as {rest of hash: times
    seen}; None if the service couldn't be reached. HIBP's padding entries (seen 0 times)
    are left out. Cached for a day: the list changes rarely and nothing about it is secret."""
    prefix = prefix.upper()
    key = f"hibp-range:{prefix}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    try:
        body = _fetch_range(prefix)
    except OSError:
        logger.warning("Breached-password check unavailable")
        return None
    found = {}
    for line in body.splitlines():
        candidate, _, count = line.partition(":")
        count = int(count.strip() or 0)
        if count:
            found[candidate.strip()] = count
    cache.set(key, found, RANGE_CACHE_SECONDS)
    return found


def breach_count(password: str) -> int | None:
    """How many times this password appears in breaches; None if the check couldn't run."""
    digest = hashlib.sha1(password.encode(), usedforsecurity=False).hexdigest().upper()
    found = breached_suffixes(digest[:5])
    if found is None:
        return None
    return found.get(digest[5:], 0)


class BreachedPasswordValidator:
    def validate(self, password, user=None):
        if breach_count(password):
            raise ValidationError(
                "This password has appeared in a data breach, so it isn't safe to use. "
                "Please choose a different one.",
                code="password_breached",
            )

    def get_help_text(self):
        return "Your password can't be one that has appeared in a known data breach."
