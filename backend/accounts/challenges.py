"""The step between "password (or Google, or invite) was right" and "signed in" for people with
two-factor on: a short-lived challenge that must be answered with an app or backup code.

A challenge lasts 5 minutes, works on the site it was made for only, allows 5 wrong codes,
and is used up once answered.
"""

import hashlib
import secrets

from django.core.cache import cache

from common.errors import DomainError

TTL = 5 * 60
MAX_ATTEMPTS = 5


class ChallengeInvalid(DomainError):
    status_code = 401
    code = "two_factor_challenge_invalid"
    default_message = "That sign-in attempt has expired. Please sign in again."


def _key(challenge: str) -> str:
    return "2fa-challenge:" + hashlib.sha256(challenge.encode()).hexdigest()


def create(*, user_id: int, tenant_id: int | None, method: str) -> str:
    challenge = secrets.token_urlsafe(32)
    cache.set(
        _key(challenge),
        {"user_id": user_id, "tenant_id": tenant_id, "method": method, "attempts": 0},
        TTL,
    )
    return challenge


def peek(challenge: str, tenant_id: int | None) -> dict:
    data = cache.get(_key(challenge or ""))
    if data is None or data["tenant_id"] != tenant_id:
        raise ChallengeInvalid()
    return data


def record_failure(challenge: str, data: dict) -> None:
    data["attempts"] += 1
    if data["attempts"] >= MAX_ATTEMPTS:
        cache.delete(_key(challenge))
    else:
        cache.set(_key(challenge), data, TTL)


def use_up(challenge: str) -> bool:
    return bool(cache.delete(_key(challenge)))
