"""Rate limits can be switched off for local testing, and never on the live site."""

from django.conf import settings
from django.test import override_settings

from accounts.tests.helpers import APP
from common.checks import rate_limits_on
from tenants.tests.factories import TenantFactory


def check(client, tenant):
    from accounts.tests.helpers import host

    return client.get("/api/v1/accounts/password-check/ABCDE", HTTP_HOST=host(tenant), **APP)


@override_settings(
    RATE_LIMITS_ENABLED=False,
    THROTTLE_RATES={**settings.THROTTLE_RATES, "password_check_ip": "1/h"},
)
def test_switched_off_means_no_limit(client, db):
    tenant = TenantFactory()
    assert all(check(client, tenant).status_code == 200 for _ in range(3))


@override_settings(THROTTLE_RATES={**settings.THROTTLE_RATES, "password_check_ip": "1/h"})
def test_on_by_default(client, db):
    tenant = TenantFactory()
    check(client, tenant)
    assert check(client, tenant).status_code == 429


@override_settings(DEBUG=False, RATE_LIMITS_ENABLED=False)
def test_startup_check_refuses_off_outside_development():
    assert [e.id for e in rate_limits_on()] == ["common.E001"]


@override_settings(DEBUG=True, RATE_LIMITS_ENABLED=False)
def test_off_is_fine_in_development():
    assert rate_limits_on() == []


def test_production_settings_force_it_on():
    source = (settings.BASE_DIR / "config" / "settings" / "prod.py").read_text()
    assert "RATE_LIMITS_ENABLED = True" in source
