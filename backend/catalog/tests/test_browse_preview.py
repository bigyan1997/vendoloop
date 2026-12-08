"""The team's catalogue preview ("Visit site"): what customers can see, at base prices."""

from decimal import Decimal

import pytest
from django.utils import timezone

from catalog.models import PrivacyGroup
from catalog.tests.factories import CategoryFactory, VariantFactory
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

PREVIEW = "/api/v1/catalog/browse/preview"


@pytest.fixture
def tenant():
    return TenantFactory()


def products(data):
    return {p["name"]: p for c in data for p in c["products"]}


def test_staff_see_every_product_customers_could_see_at_base_price(client, tenant):
    bread = CategoryFactory(tenant=tenant, name="Bread")
    VariantFactory(product__category=bread, product__name="Sourdough", base_price=Decimal("6.50"))
    hotels = VariantFactory(product__category=bread, product__name="Hotel loaf")
    group = PrivacyGroup.objects.create(tenant=tenant, name="Hotels")
    hotels.product.privacy_groups.add(group)
    VariantFactory(product__category=bread, product__name="Hidden", product__is_active=False)
    VariantFactory(product__category=bread, product__name="Old", archived_at=timezone.now())

    shown = products(staff_api(client, tenant).get(PREVIEW).json())
    assert set(shown) == {"Sourdough", "Hotel loaf"}
    assert shown["Sourdough"]["variants"][0]["price"] == "6.50"
    assert shown["Sourdough"]["only_some_customers"] is False
    assert shown["Hotel loaf"]["only_some_customers"] is True


def test_customers_cant_use_the_preview_or_learn_what_is_restricted(client, tenant):
    VariantFactory(product__category=CategoryFactory(tenant=tenant))
    api = cafe_api(client, tenant)
    assert api.get(PREVIEW).status_code == 403
    assert "only_some_customers" not in str(api.get("/api/v1/catalog/browse").json())


def test_signed_out_is_refused(client, tenant):
    assert client.get(PREVIEW, HTTP_HOST=f"{tenant.slug}.localhost").status_code in (401, 403)


def test_only_this_wholesalers_products(client, tenant):
    VariantFactory(
        product__category=CategoryFactory(tenant=TenantFactory()), product__name="Theirs"
    )
    assert products(staff_api(client, tenant).get(PREVIEW).json()) == {}
