"""The wholesaler-wide default cutoff: staff can read it, only the owner can change it."""

from datetime import time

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
    assert data == {"default_cutoff_days_before": 1, "default_cutoff_time": "14:00:00"}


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
