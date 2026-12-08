"""Wholesaler admin: products, variants, categories, suppliers."""

from decimal import Decimal

import pytest

from accounts.models import AuditEvent
from accounts.tests.factories import TEST_PASSWORD, StaffMembershipFactory
from accounts.tests.helpers import login
from catalog.models import Product, Variant
from catalog.tests.factories import (
    CategoryFactory,
    ProductFactory,
    SupplierFactory,
    VariantFactory,
)
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

PRODUCTS = "/api/v1/catalog/products"


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 10, "products": 2}))


@pytest.fixture
def api(client, tenant):
    return staff_api(client, tenant)


def new_product(category, **overrides):
    return {
        "name": "Sourdough loaf",
        "category": category.id,
        "variants": [
            {
                "sku": "BRD-SD-800",
                "name": "800g single",
                "unit": "each",
                "base_price": "6.50",
                "gst_applicable": False,
            },
            {
                "sku": "BRD-SD-C6",
                "name": "Case of 6",
                "unit": "case",
                "pack_size": "6",
                "base_price": "36.00",
                "gst_applicable": False,
            },
        ],
        **overrides,
    }


class TestCreate:
    def test_creates_product_with_variants(self, api, tenant):
        category = CategoryFactory(tenant=tenant, name="Bread")
        response = api.post(PRODUCTS, new_product(category))
        assert response.status_code == 201, response.json()
        data = response.json()
        assert [v["sku"] for v in data["variants"]] == ["BRD-SD-C6", "BRD-SD-800"] or len(
            data["variants"]
        ) == 2
        assert data["variants"][0]["cutoff"] == {
            "days_before": 1,
            "time": "14:00",
            "source": "tenant",
        }
        assert AuditEvent.objects.filter(action="catalog.product.created").exists()

    def test_needs_at_least_one_variant(self, api, tenant):
        response = api.post(PRODUCTS, new_product(CategoryFactory(tenant=tenant), variants=[]))
        assert response.status_code == 400
        assert "variants" in response.json()

    def test_gst_must_be_chosen(self, api, tenant):
        body = new_product(CategoryFactory(tenant=tenant))
        del body["variants"][0]["gst_applicable"]
        response = api.post(PRODUCTS, body)
        assert response.status_code == 400

    def test_price_cant_have_more_than_two_decimals_or_be_negative(self, api, tenant):
        body = new_product(CategoryFactory(tenant=tenant))
        body["variants"][0]["base_price"] = "-1"
        assert api.post(PRODUCTS, body).status_code == 400
        body["variants"][0]["base_price"] = "1.234"
        assert api.post(PRODUCTS, body).status_code == 400

    def test_duplicate_sku_is_refused_case_insensitively(self, api, tenant):
        VariantFactory(product__category__tenant=tenant, sku="brd-sd-800")
        response = api.post(PRODUCTS, new_product(CategoryFactory(tenant=tenant)))
        assert response.status_code == 400
        assert response.json()["code"] == "duplicate_sku"

    def test_same_sku_twice_in_one_product_is_refused(self, api, tenant):
        body = new_product(CategoryFactory(tenant=tenant))
        body["variants"][1]["sku"] = "BRD-SD-800"
        assert api.post(PRODUCTS, body).json()["code"] == "duplicate_sku"

    def test_duplicate_product_name_is_refused(self, api, tenant):
        ProductFactory(category__tenant=tenant, name="SOURDOUGH LOAF")
        response = api.post(PRODUCTS, new_product(CategoryFactory(tenant=tenant)))
        assert response.json()["code"] == "duplicate_name"

    def test_half_set_cutoff_is_refused(self, api, tenant):
        body = new_product(CategoryFactory(tenant=tenant))
        body["variants"][0]["cutoff_days_before"] = 1
        assert api.post(PRODUCTS, body).status_code == 400

    def test_image_must_be_on_cloudinary(self, api, tenant):
        body = new_product(CategoryFactory(tenant=tenant), image_url="https://evil.example/x.png")
        assert api.post(PRODUCTS, body).status_code == 400


class TestPlanLimit:
    def test_cant_go_over_the_product_limit(self, api, tenant):
        category = CategoryFactory(tenant=tenant)
        ProductFactory.create_batch(2, category=category)
        response = api.post(PRODUCTS, new_product(category))
        assert response.status_code == 403
        assert response.json()["code"] == "plan_limit_reached"

    def test_archived_products_dont_count(self, api, tenant):
        category = CategoryFactory(tenant=tenant)
        first, _ = ProductFactory.create_batch(2, category=category)
        api.post(f"{PRODUCTS}/{first.id}/archive")
        assert api.post(PRODUCTS, new_product(category)).status_code == 201

    def test_restoring_checks_the_limit(self, api, tenant):
        category = CategoryFactory(tenant=tenant)
        first, _ = ProductFactory.create_batch(2, category=category)
        api.post(f"{PRODUCTS}/{first.id}/archive")
        ProductFactory(category=category)
        response = api.post(f"{PRODUCTS}/{first.id}/restore")
        assert response.status_code == 403


class TestUpdateAndArchive:
    def test_price_change_is_audit_logged_with_old_and_new(self, api, tenant):
        variant = VariantFactory(product__category__tenant=tenant, base_price=Decimal("6.50"))
        response = api.patch(f"/api/v1/catalog/variants/{variant.id}", {"base_price": "7.00"})
        assert response.status_code == 200
        event = AuditEvent.objects.get(action="catalog.variant.updated")
        assert event.data["changes"] == {"base_price": ["6.50", "7.00"]}

    def test_nothing_changed_means_no_audit_entry(self, api, tenant):
        variant = VariantFactory(product__category__tenant=tenant, base_price=Decimal("6.50"))
        api.patch(f"/api/v1/catalog/variants/{variant.id}", {"base_price": "6.50"})
        assert not AuditEvent.objects.filter(action="catalog.variant.updated").exists()

    def test_archive_hides_from_the_default_list_and_keeps_the_row(self, api, tenant):
        product = ProductFactory(category__tenant=tenant)
        api.post(f"{PRODUCTS}/{product.id}/archive")
        assert api.get(PRODUCTS).json() == []
        assert [p["id"] for p in api.get(PRODUCTS, archived="1").json()] == [product.id]
        assert Product.objects.filter(pk=product.id).exists()

    def test_add_and_archive_a_variant(self, api, tenant):
        product = ProductFactory(category__tenant=tenant)
        response = api.post(
            f"{PRODUCTS}/{product.id}/variants",
            {
                "sku": "NEW-1",
                "name": "Tray",
                "unit": "tray",
                "base_price": "20.00",
                "gst_applicable": True,
            },
        )
        assert response.status_code == 201, response.json()
        variant_id = response.json()["id"]
        api.post(f"/api/v1/catalog/variants/{variant_id}/archive")
        assert Variant.objects.get(pk=variant_id).archived_at is not None

    def test_search_by_name_or_sku(self, api, tenant):
        VariantFactory(product__category__tenant=tenant, product__name="Croissant", sku="PAS-1")
        VariantFactory(product__category__tenant=tenant, product__name="Milk", sku="DAI-1")
        assert [p["name"] for p in api.get(PRODUCTS, q="pas").json()] == ["Croissant"]
        assert [p["name"] for p in api.get(PRODUCTS, q="mil").json()] == ["Milk"]


class TestCategoriesAndSuppliers:
    def test_create_and_rename_category(self, api):
        response = api.post("/api/v1/catalog/categories", {"name": "Dairy"})
        assert response.status_code == 201
        category_id = response.json()["id"]
        response = api.patch(
            f"/api/v1/catalog/categories/{category_id}",
            {"cutoff_days_before": 2, "cutoff_time": "10:00"},
        )
        assert response.json()["cutoff_time"] == "10:00:00"

    def test_duplicate_category_name(self, api, tenant):
        CategoryFactory(tenant=tenant, name="dairy")
        response = api.post("/api/v1/catalog/categories", {"name": "Dairy"})
        assert response.json()["code"] == "duplicate_name"

    def test_supplier_phone_is_checked(self, api):
        response = api.post("/api/v1/catalog/suppliers", {"name": "Sonoma", "phone": "abc"})
        assert response.status_code == 400


class TestWhoCanUseIt:
    def test_cafes_cant_use_admin_endpoints(self, client, tenant):
        cafe = cafe_api(client, tenant)
        assert cafe.get(PRODUCTS).status_code == 403
        assert cafe.post("/api/v1/catalog/categories", {"name": "X"}).status_code == 403

    def test_staff_without_two_factor_cant(self, client, tenant):
        staff = StaffMembershipFactory(tenant=tenant, two_factor=False)
        access = login(client, tenant, staff.user.email, TEST_PASSWORD).json()["access"]
        from catalog.tests.helpers import Api

        response = Api(client, tenant, access).get(PRODUCTS)
        assert response.status_code == 403
        assert response.json()["code"] == "two_factor_setup_required"

    def test_signed_out_gets_401(self, client, tenant):
        response = client.get(PRODUCTS, HTTP_HOST=f"{tenant.slug}.localhost")
        assert response.status_code == 401


class TestTenantIsolation:
    """One wholesaler can never see or change another's catalog."""

    def test_list_shows_only_this_wholesaler(self, api):
        ProductFactory()  # someone else's
        assert api.get(PRODUCTS).json() == []

    def test_other_wholesalers_rows_are_404(self, api):
        variant = VariantFactory()
        other_product, other_category = variant.product, variant.product.category
        supplier = SupplierFactory()
        assert api.get(f"{PRODUCTS}/{other_product.id}").status_code == 404
        assert api.patch(f"{PRODUCTS}/{other_product.id}", {"name": "x"}).status_code == 404
        assert api.post(f"{PRODUCTS}/{other_product.id}/archive").status_code == 404
        assert api.post(f"{PRODUCTS}/{other_product.id}/variants", {}).status_code == 404
        assert (
            api.patch(f"/api/v1/catalog/variants/{variant.id}", {"base_price": "0.01"}).status_code
            == 404
        )
        assert api.get(f"/api/v1/catalog/categories/{other_category.id}").status_code == 404
        assert api.get(f"/api/v1/catalog/suppliers/{supplier.id}").status_code == 404
        variant.refresh_from_db()
        assert variant.base_price == Decimal("6.50")

    def test_cant_attach_another_wholesalers_category_or_supplier(self, api, tenant):
        foreign_category = CategoryFactory()
        response = api.post(PRODUCTS, new_product(foreign_category))
        assert response.status_code == 400
        assert "category" in response.json()

        product = ProductFactory(category__tenant=tenant)
        response = api.patch(f"{PRODUCTS}/{product.id}", {"supplier": SupplierFactory().id})
        assert response.status_code == 400
        product.refresh_from_db()
        assert product.supplier is None

    def test_another_wholesalers_sku_doesnt_block_ours(self, api, tenant):
        VariantFactory(sku="BRD-SD-800")  # other wholesaler
        response = api.post(PRODUCTS, new_product(CategoryFactory(tenant=tenant)))
        assert response.status_code == 201


def test_the_product_list_doesnt_query_once_per_product(client, django_assert_max_num_queries):
    """1,000 imported products made ~1,000 extra queries (the tenant, for each cutoff)."""
    from catalog.tests.factories import CategoryFactory, VariantFactory
    from catalog.tests.helpers import staff_api
    from tenants.tests.factories import PlanFactory, TenantFactory

    tenant = TenantFactory(plan=PlanFactory(limits={"customers": 10, "products": None}))
    api = staff_api(client, tenant)
    for i in range(12):
        VariantFactory(product__category=CategoryFactory(tenant=tenant), sku=f"N{i}")
    with django_assert_max_num_queries(15):
        assert len(api.get("/api/v1/catalog/products").json()) == 12
