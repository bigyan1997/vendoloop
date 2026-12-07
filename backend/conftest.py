import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def _clear_cache(db):
    """Rate-limit counters live in the cache; start every test with a clean slate."""
    cache.clear()


@pytest.fixture(autouse=True)
def _no_outside_calls(monkeypatch):
    """Tests never call Cloudflare or Have I Been Pwned. Any non-empty Turnstile token
    passes (except "fail"), and no password counts as breached (except "breached-password")."""
    monkeypatch.setattr(
        "accounts.bot_protection._siteverify",
        lambda secret, token, ip: {"success": token != "fail"},
    )
    monkeypatch.setattr(
        "accounts.password_validation._fetch_range",
        lambda prefix: _fake_range(prefix),
    )


@pytest.fixture(autouse=True)
def _run_on_commit_now(monkeypatch):
    """In production, emails are sent only after the database change is saved
    (transaction.on_commit). Tests run inside a transaction that is never saved,
    so run those callbacks straight away instead."""
    monkeypatch.setattr(
        "django.db.transaction.on_commit", lambda func, using=None, robust=False: func()
    )


def _fake_range(prefix):
    import hashlib

    digest = hashlib.sha1(b"breached-password-123").hexdigest().upper()
    return (
        f"{digest[5:]}:42\r\n" if digest[:5] == prefix else "0000000000000000000000000000000000A:0"
    )


@pytest.fixture(autouse=True)
def _media_in_tmp(settings, tmp_path):
    """Uploaded files from tests go to a throwaway folder, never backend/media."""
    settings.MEDIA_ROOT = tmp_path / "media"
