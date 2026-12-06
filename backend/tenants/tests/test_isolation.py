"""TenantModel.for_tenant() must only ever return one wholesaler's rows.

Uses a throwaway model created just for this test, since no real tenant-owned
tables exist yet. Each module adds its own isolation test for its real models.
"""

import pytest
from django.db import connection, models

from common.models import TenantModel
from tenants.tests.factories import TenantFactory


class IsolationProbe(TenantModel):
    label = models.CharField(max_length=20)

    class Meta:
        app_label = "tenants"


@pytest.fixture
def probe_table(db):
    # Postgres can roll back table creation, so the test's own rollback removes it again.
    with connection.schema_editor() as editor:
        editor.create_model(IsolationProbe)


def test_for_tenant_returns_only_that_tenants_rows(probe_table):
    alpha, beta = TenantFactory(), TenantFactory()
    IsolationProbe.objects.create(tenant=alpha, label="alpha row")
    IsolationProbe.objects.create(tenant=beta, label="beta row")

    labels = list(IsolationProbe.objects.for_tenant(alpha).values_list("label", flat=True))

    assert labels == ["alpha row"]


def test_for_tenant_refuses_a_missing_tenant(probe_table):
    with pytest.raises(ValueError):
        IsolationProbe.objects.for_tenant(None)
