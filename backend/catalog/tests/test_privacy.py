"""Privacy groups: a product restricted to groups is only seen by cafés in one of them.
Products with no groups are seen by every approved café."""

import pytest

from accounts.models import AuditEvent
from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory, CustomerFactory
from accounts.tests.helpers import login
from catalog.models import PrivacyGroup
from catalog.tests.factories import CategoryFactory, ProductFactory, VariantFactory
from catalog.tests.helpers import Api, cafe_api, staff_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

GROUPS = "/api/v1/catalog/privacy-groups"
BROWSE = "/api/v1/catalog/browse"
PRODUCTS = "/api/v1/catalog/products"


@pytest.fixture
def tenant():
    return TenantFactory()


@pytest.fixture
def admin(client, tenant):
    return staff_api(client, tenant)


def signed_in_cafe(client, tenant):
    membership = CafeMembershipFactory(customer__tenant=tenant)
    access = login(client, tenant, membership.user.email, TEST_PASSWORD).json()["access"]
    return membership.customer, Api(client, tenant, access)


def product_names(api):
    return {p["name"] for c in api.get(BROWSE).json() for p in c["products"]}


class TestWhatCafesSee:
    def test_unrestricted_products_are_seen_by_everyone(self, client, tenant):
        VariantFactory(product__category=CategoryFactory(tenant=tenant), product__name="Bread")
        _, cafe = signed_in_cafe(client, tenant)
        assert product_names(cafe) == {"Bread"}

    def test_restricted_product_only_for_cafes_in_a_group(self, client, tenant):
        category = CategoryFactory(tenant=tenant)
        VariantFactory(product__category=category, product__name="Bread")
        secret = VariantFactory(product__category=category, product__name="Wagyu").product
        hotels = PrivacyGroup.objects.create(tenant=tenant, name="Hotels")
        vips = PrivacyGroup.objects.create(tenant=tenant, name="VIPs")
        secret.privacy_groups.set([hotels, vips])

        member, member_api = signed_in_cafe(client, tenant)
        vips.customers.add(member)
        _, outsider_api = signed_in_cafe(client, tenant)

        assert product_names(member_api) == {"Bread", "Wagyu"}  # in one of the two groups
        assert product_names(outsider_api) == {"Bread"}

    def test_no_duplicates_when_a_cafe_is_in_several_of_the_groups(self, client, tenant):
        product = VariantFactory(product__category=CategoryFactory(tenant=tenant)).product
        a = PrivacyGroup.objects.create(tenant=tenant, name="A")
        b = PrivacyGroup.objects.create(tenant=tenant, name="B")
        product.privacy_groups.set([a, b])
        member, api = signed_in_cafe(client, tenant)
        a.customers.add(member)
        b.customers.add(member)
        products = api.get(BROWSE).json()[0]["products"]
        assert len(products) == 1
        assert len(products[0]["variants"]) == 1


class TestAdmin:
    def test_create_rename_list(self, admin, tenant):
        r = admin.post(GROUPS, {"name": "Hotels"})
        assert r.status_code == 201
        group_id = r.json()["id"]
        assert admin.post(GROUPS, {"name": "hotels"}).status_code == 400
        assert (
            admin.patch(f"{GROUPS}/{group_id}", {"name": "Hotel chains"}).json()["name"]
            == "Hotel chains"
        )
        assert admin.get(GROUPS).json() == [
            {"id": group_id, "name": "Hotel chains", "product_count": 0, "customer_ids": []}
        ]

    def test_restrict_a_product(self, admin, tenant):
        group = PrivacyGroup.objects.create(tenant=tenant, name="Hotels")
        product = ProductFactory(tenant=tenant, category=CategoryFactory(tenant=tenant))
        r = admin.patch(f"{PRODUCTS}/{product.id}", {"privacy_groups": [group.id]})
        assert r.status_code == 200, r.json()
        assert r.json()["privacy_groups"] == [group.id]
        assert AuditEvent.objects.filter(action="catalog.product.privacy_changed").exists()
        assert (
            admin.patch(f"{PRODUCTS}/{product.id}", {"privacy_groups": []}).json()["privacy_groups"]
            == []
        )

    def test_new_product_can_start_restricted(self, admin, tenant):
        group = PrivacyGroup.objects.create(tenant=tenant, name="Hotels")
        r = admin.post(
            PRODUCTS,
            {
                "name": "Wagyu",
                "category": CategoryFactory(tenant=tenant).id,
                "privacy_groups": [group.id],
                "variants": [
                    {"sku": "W-1", "name": "1kg", "unit": "kg", "pack_size": "1",
                     "base_price": "80.00", "gst_applicable": False}
                ],
            },
        )  # fmt: skip
        assert r.status_code == 201, r.json()
        assert r.json()["privacy_groups"] == [group.id]

    def test_cannot_delete_a_group_that_restricts_products(self, admin, tenant):
        group = PrivacyGroup.objects.create(tenant=tenant, name="Hotels")
        ProductFactory(tenant=tenant, category=CategoryFactory(tenant=tenant)).privacy_groups.add(
            group
        )
        r = admin.delete(f"{GROUPS}/{group.id}")
        assert r.status_code == 400
        assert r.json()["code"] == "privacy_group_in_use"
        assert PrivacyGroup.objects.filter(pk=group.pk).exists()

    def test_put_a_cafe_in_groups(self, admin, tenant):
        a = PrivacyGroup.objects.create(tenant=tenant, name="A")
        b = PrivacyGroup.objects.create(tenant=tenant, name="B")
        cafe = CustomerFactory(tenant=tenant)
        url = f"/api/v1/catalog/customers/{cafe.id}/privacy-groups"
        r = admin.put(url, {"privacy_groups": [a.id, b.id]})
        assert r.json() == {"privacy_groups": [a.id, b.id]}
        assert set(a.customers.all()) == {cafe}
        assert admin.get(url).json() == {"privacy_groups": [a.id, b.id]}


class TestTenantIsolation:
    def test_another_wholesalers_group_cannot_be_used_or_seen(self, admin, tenant):
        theirs = PrivacyGroup.objects.create(tenant=TenantFactory(), name="Theirs")
        product = ProductFactory(tenant=tenant, category=CategoryFactory(tenant=tenant))
        r = admin.patch(f"{PRODUCTS}/{product.id}", {"privacy_groups": [theirs.id]})
        assert r.status_code == 400
        assert admin.get(GROUPS).json() == []
        assert admin.patch(f"{GROUPS}/{theirs.id}", {"name": "x"}).status_code == 404
        assert admin.delete(f"{GROUPS}/{theirs.id}").status_code == 404

    def test_another_wholesalers_cafe_is_404(self, admin, tenant):
        theirs = CustomerFactory(tenant=TenantFactory())
        url = f"/api/v1/catalog/customers/{theirs.id}/privacy-groups"
        assert admin.get(url).status_code == 404
        mine = PrivacyGroup.objects.create(tenant=tenant, name="Mine")
        assert admin.put(url, {"privacy_groups": [mine.id]}).status_code == 404
        assert not mine.customers.exists()

    def test_another_wholesalers_group_cannot_be_given_to_my_cafe(self, admin, tenant):
        theirs = PrivacyGroup.objects.create(tenant=TenantFactory(), name="Theirs")
        cafe = CustomerFactory(tenant=tenant)
        url = f"/api/v1/catalog/customers/{cafe.id}/privacy-groups"
        assert admin.put(url, {"privacy_groups": [theirs.id]}).status_code == 400
        assert not theirs.customers.exists()

    def test_cafes_cannot_manage_groups(self, client, tenant):
        assert cafe_api(client, tenant).get(GROUPS).status_code == 403


def test_dashboard_counts_products_by_status(admin, tenant):
    from django.utils import timezone

    category = CategoryFactory(tenant=tenant)
    ProductFactory(tenant=tenant, category=category)
    ProductFactory(tenant=tenant, category=category, is_active=False)
    ProductFactory(tenant=tenant, category=category, archived_at=timezone.now())
    data = admin.get("/api/v1/tenant-settings/overview").json()
    assert data["products"] == {"showing": 1, "hidden": 1, "archived": 1}


def test_browse_shows_how_much_notice_each_product_needs(client, tenant):
    from datetime import time

    variant = VariantFactory(
        product__category__tenant=tenant, cutoff_days_before=3, cutoff_time=time(11, 30)
    )
    found = [
        v
        for c in cafe_api(client, tenant).get(BROWSE).json()
        for p in c["products"]
        for v in p["variants"]
        if v["id"] == variant.pk
    ]
    assert found[0]["notice_days"] == 3
    assert found[0]["closes_at"] == "11:30"
