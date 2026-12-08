"""What cafés see: only what they can order, only from this wholesaler, nothing internal."""

import pytest
from django.utils import timezone

from catalog.tests.factories import CategoryFactory, SupplierFactory, VariantFactory
from catalog.tests.helpers import cafe_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

BROWSE = "/api/v1/catalog/browse"


@pytest.fixture
def tenant():
    return TenantFactory()


def test_approved_cafe_sees_orderable_products_by_category(client, tenant):
    bread = CategoryFactory(tenant=tenant, name="Bread")
    variant = VariantFactory(
        product__category=bread,
        product__name="Sourdough",
        product__supplier=SupplierFactory(tenant=tenant),
    )
    data = cafe_api(client, tenant).get(BROWSE).json()
    assert data == [
        {
            "id": bread.id,
            "name": "Bread",
            "parent": None,
            "products": [
                {
                    "id": variant.product.id,
                    "name": "Sourdough",
                    "description": "",
                    "description_rich": {"type": "doc", "content": []},
                    "image_url": None,
                    "options": [],
                    "variants": [
                        {
                            "id": variant.id,
                            "sku": variant.sku,
                            "name": "Single",
                            "unit": "each",
                            "pack_size": "1.000",
                            "gst_applicable": False,
                            "price": "6.50",
                            "breaks": [],
                            "notice_days": 1,
                            "closes_at": "14:00",
                        }
                    ],
                }
            ],
        }
    ]


def test_internal_details_are_never_shown(client, tenant):
    VariantFactory(
        product__category__tenant=tenant, product__supplier=SupplierFactory(tenant=tenant)
    )
    text = cafe_api(client, tenant).get(BROWSE).content.decode()
    for hidden in ("supplier", "base_price", "archived_at", "cutoff"):
        assert hidden not in text


def test_switched_off_or_archived_things_are_hidden(client, tenant):
    shown = VariantFactory(product__category__tenant=tenant)
    VariantFactory(product=shown.product, is_active=False)
    VariantFactory(product=shown.product, archived_at=timezone.now())
    VariantFactory(product__category__tenant=tenant, product__is_active=False)
    VariantFactory(product__category__tenant=tenant, product__archived_at=timezone.now())
    VariantFactory(product__category__tenant=tenant, product__category__is_active=False)
    data = cafe_api(client, tenant).get(BROWSE).json()
    assert len(data) == 1
    assert [v["id"] for v in data[0]["products"][0]["variants"]] == [shown.id]


def test_product_with_no_orderable_variant_is_hidden(client, tenant):
    VariantFactory(product__category__tenant=tenant, is_active=False)
    assert cafe_api(client, tenant).get(BROWSE).json() == []


def test_other_wholesalers_products_never_appear(client, tenant):
    VariantFactory()
    assert cafe_api(client, tenant).get(BROWSE).json() == []


@pytest.mark.parametrize("status", ["pending", "rejected"])
def test_cafes_not_approved_see_nothing(client, tenant, status):
    VariantFactory(product__category__tenant=tenant)
    response = cafe_api(client, tenant, status=status).get(BROWSE)
    assert response.status_code == 403


class TestPrices:
    """Each café sees its own price (worked out by pricing.get_price) and nothing else."""

    def test_cafe_sees_its_price_list_price_and_cheaper_breaks(self, client, tenant):
        from decimal import Decimal

        from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory
        from accounts.tests.helpers import login
        from catalog.tests.helpers import Api
        from pricing.tests.factories import (
            CustomerPricingFactory,
            PriceListFactory,
            PriceListItemFactory,
        )

        variant = VariantFactory(product__category__tenant=tenant, base_price=Decimal("6.50"))
        price_list = PriceListFactory(tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=variant, min_qty=1, price="4.50")
        PriceListItemFactory(price_list=price_list, variant=variant, min_qty=10, price="4.10")
        cafe = CafeMembershipFactory(customer__tenant=tenant)
        CustomerPricingFactory(customer=cafe.customer, price_list=price_list)
        access = login(client, tenant, cafe.user.email, TEST_PASSWORD).json()["access"]

        mine = Api(client, tenant, access).get(BROWSE).json()[0]["products"][0]["variants"][0]
        assert mine["price"] == "4.50"
        assert mine["breaks"] == [{"min_qty": 10, "price": "4.10"}]

        # Another café at the same wholesaler, on no list, sees the base price.
        theirs = cafe_api(client, tenant).get(BROWSE).json()[0]["products"][0]["variants"][0]
        assert (theirs["price"], theirs["breaks"]) == ("6.50", [])
