"""Ordering settings (default cutoff, delivery days, minimum order, payment terms, orders
email): staff can read them, only the owner can change them."""

from datetime import time
from decimal import Decimal

import pytest

from accounts.models import AuditEvent, Role
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/tenant-settings/ordering"


@pytest.fixture
def tenant():
    return TenantFactory()


def test_defaults_to_one_day_before_at_2pm(client, tenant):
    data = staff_api(client, tenant).get(URL).json()
    assert data == {
        "default_cutoff_days_before": 1,
        "default_cutoff_time": "14:00:00",
        "delivery_weekdays": [0, 1, 2, 3, 4],  # Monday to Friday
        "minimum_order": "0.00",  # off
        "payment_terms_days": 14,
        "orders_email": "",
    }


def test_owner_can_change_it_and_it_is_audit_logged(client, tenant):
    api = staff_api(client, tenant, role=Role.TENANT_OWNER)
    response = api.patch(URL, {"default_cutoff_days_before": 2, "default_cutoff_time": "09:30"})
    assert response.status_code == 200
    tenant.refresh_from_db()
    assert (tenant.default_cutoff_days_before, tenant.default_cutoff_time) == (2, time(9, 30))
    assert AuditEvent.objects.filter(action="tenant.ordering_settings.updated").exists()


def test_staff_cant_change_it(client, tenant):
    response = staff_api(client, tenant).patch(URL, {"default_cutoff_days_before": 3})
    assert response.status_code == 403


def test_more_than_14_days_is_refused(client, tenant):
    api = staff_api(client, tenant, role=Role.TENANT_OWNER)
    assert api.patch(URL, {"default_cutoff_days_before": 15}).status_code == 400


def test_cafes_cant_see_it(client, tenant):
    assert cafe_api(client, tenant).get(URL).status_code == 403


def test_owner_sets_delivery_days_minimum_terms_and_email(client, tenant):
    api = staff_api(client, tenant, role=Role.TENANT_OWNER)
    r = api.patch(
        URL,
        {
            "delivery_weekdays": [5, 1, 3],
            "minimum_order": "80.00",
            "payment_terms_days": 30,
            "orders_email": "orders@harbour.test",
        },
    )
    assert r.status_code == 200, r.json()
    assert r.json()["delivery_weekdays"] == [1, 3, 5]  # sorted
    tenant.refresh_from_db()
    assert tenant.minimum_order == Decimal("80.00")
    assert (tenant.payment_terms_days, tenant.orders_email) == (30, "orders@harbour.test")


@pytest.mark.parametrize(
    "data",
    [
        {"delivery_weekdays": []},
        {"delivery_weekdays": [7]},
        {"delivery_weekdays": [1, 1]},
        {"delivery_weekdays": ["mon"]},
        {"delivery_weekdays": "0,1"},
        {"minimum_order": "-1"},
        {"minimum_order": "12.345"},
        {"payment_terms_days": 91},
        {"payment_terms_days": -1},
        {"orders_email": "not an email"},
    ],
)
def test_bad_values_are_refused(client, tenant, data):
    api = staff_api(client, tenant, role=Role.TENANT_OWNER)
    assert api.patch(URL, data).status_code == 400


def test_delivery_days_are_in_tenant_config(client, tenant):
    tenant.delivery_weekdays = [0, 2]
    tenant.save()
    data = client.get("/api/v1/tenant-config", HTTP_HOST=f"{tenant.slug}.localhost").json()
    assert data["delivery_weekdays"] == [0, 2]
