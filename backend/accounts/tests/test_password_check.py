"""The live "has this password leaked?" check used while someone types a new password.

The browser hashes the password itself and sends only the first 5 characters of the hash,
so the password (and even its full hash) never reaches our server."""

import hashlib

import pytest
from django.conf import settings
from django.test import override_settings

from accounts import password_validation
from accounts.tests.helpers import APP
from tenants.tests.factories import TenantFactory

from .helpers import host

LEAKED = hashlib.sha1(b"breached-password-123").hexdigest().upper()


@pytest.fixture
def tenant():
    return TenantFactory()


def check(client, tenant, prefix, **extra):
    return client.get(
        f"/api/v1/accounts/password-check/{prefix}",
        HTTP_HOST=host(tenant),
        **{**APP, **extra},
    )


def test_returns_leaked_hash_endings_for_the_prefix(client, tenant):
    response = check(client, tenant, LEAKED[:5])

    assert response.status_code == 200
    assert response.json() == {"available": True, "suffixes": [LEAKED[5:]]}


def test_lowercase_prefix_works(client, tenant):
    response = check(client, tenant, LEAKED[:5].lower())

    assert response.json()["suffixes"] == [LEAKED[5:]]


def test_padding_lines_are_left_out(client, tenant):
    # The fake range for other prefixes has only a count-0 padding line.
    response = check(client, tenant, "00000")

    assert response.json() == {"available": True, "suffixes": []}


@pytest.mark.parametrize("bad", ["1234", "123456", "GGGGG", "12%2034"])
def test_anything_but_five_hex_characters_is_refused(client, tenant, bad):
    assert check(client, tenant, bad).status_code in (400, 404)


def test_needs_the_app_header(client, tenant):
    response = client.get(f"/api/v1/accounts/password-check/{LEAKED[:5]}", HTTP_HOST=host(tenant))

    assert response.status_code == 403


def test_outage_says_unavailable_instead_of_failing(client, tenant, monkeypatch):
    def unreachable(prefix):
        raise OSError("down")

    monkeypatch.setattr(password_validation, "_fetch_range", unreachable)

    response = check(client, tenant, LEAKED[:5])

    assert response.json() == {"available": False, "suffixes": []}


def test_answers_are_cached_so_we_ask_once_a_day(client, tenant, monkeypatch):
    calls = []
    monkeypatch.setattr(
        password_validation, "_fetch_range", lambda prefix: calls.append(prefix) or ""
    )

    check(client, tenant, "ABCDE")
    check(client, tenant, "abcde")

    assert calls == ["ABCDE"]


@override_settings(THROTTLE_RATES={**settings.THROTTLE_RATES, "password_check_ip": "2/h"})
def test_is_rate_limited(client, tenant):
    for _ in range(2):
        assert check(client, tenant, "ABCDE").status_code == 200

    assert check(client, tenant, "ABCDE").status_code == 429
