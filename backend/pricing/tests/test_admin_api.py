"""Wholesaler admin: price lists, breaks, groups, café assignment, own prices, price check."""

from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.models import AuditEvent
from accounts.tests.factories import TEST_PASSWORD, CustomerFactory, StaffMembershipFactory
from accounts.tests.helpers import login
from catalog.tests.factories import VariantFactory
from catalog.tests.helpers import Api, cafe_api, staff_api
from pricing.models import CustomerPriceOverride, PriceListItem
from pricing.tests.factories import (
    CustomerGroupFactory,
    CustomerPricingFactory,
    OverrideFactory,
    PriceListFactory,
    PriceListItemFactory,
)
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db
D = Decimal

LISTS = "/api/v1/pricing/price-lists"
GROUPS = "/api/v1/pricing/groups"
CUSTOMERS = "/api/v1/pricing/customers"


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 10, "price_lists": 2}))


@pytest.fixture
def api(client, tenant):
    return staff_api(client, tenant)


@pytest.fixture
def variant(tenant):
    return VariantFactory(product__category__tenant=tenant, base_price=D("6.50"))


class TestWhoCanUseIt:
    def test_cafes_cannot(self, client, tenant):
        assert cafe_api(client, tenant).get(LISTS).status_code == 403

    def test_staff_without_two_factor_cannot(self, client, tenant):
        staff = StaffMembershipFactory(tenant=tenant, two_factor=False)
        access = login(client, tenant, staff.user.email, TEST_PASSWORD).json()["access"]
        response = Api(client, tenant, access).get(LISTS)
        assert response.status_code == 403
        assert response.json()["code"] == "two_factor_setup_required"


class TestPriceLists:
    def test_create_list_and_rename(self, api):
        response = api.post(LISTS, {"name": "  Wholesale A "})
        assert response.status_code == 201, response.json()
        data = response.json()
        assert data["name"] == "Wholesale A"
        assert (data["variant_count"], data["customer_count"]) == (0, 0)
        renamed = api.patch(f"{LISTS}/{data['id']}", {"name": "Cafés A"}).json()
        assert renamed["name"] == "Cafés A"
        assert AuditEvent.objects.filter(action="pricing.price_list.renamed").exists()

    def test_names_are_unique_ignoring_case(self, api, tenant):
        PriceListFactory(tenant=tenant, name="Wholesale A")
        response = api.post(LISTS, {"name": "wholesale a"})
        assert response.status_code == 400
        assert response.json()["code"] == "duplicate_name"

    def test_plan_limit_counts_only_live_lists(self, api, tenant):
        PriceListFactory(tenant=tenant)
        PriceListFactory(tenant=tenant, archived_at=timezone.now())
        assert api.post(LISTS, {"name": "Second"}).status_code == 201
        response = api.post(LISTS, {"name": "Third"})
        assert response.status_code == 403
        assert response.json()["code"] == "plan_limit_reached"

    def test_restore_also_checks_the_limit(self, api, tenant):
        archived = PriceListFactory(tenant=tenant, archived_at=timezone.now())
        PriceListFactory(tenant=tenant)
        PriceListFactory(tenant=tenant)
        response = api.post(f"{LISTS}/{archived.id}/restore")
        assert response.status_code == 403

    def test_archive_and_restore(self, api, tenant):
        price_list = PriceListFactory(tenant=tenant)
        assert api.post(f"{LISTS}/{price_list.id}/archive").json()["archived_at"]
        assert api.get(LISTS).json() == []
        assert len(api.get(LISTS, archived="1").json()) == 1
        assert api.post(f"{LISTS}/{price_list.id}/restore").json()["archived_at"] is None

    def test_counts(self, api, tenant, variant):
        price_list = PriceListFactory(tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=variant, min_qty=1)
        PriceListItemFactory(price_list=price_list, variant=variant, min_qty=10)
        CustomerPricingFactory(customer=CustomerFactory(tenant=tenant), price_list=price_list)
        data = api.get(f"{LISTS}/{price_list.id}").json()
        assert (data["variant_count"], data["customer_count"]) == (1, 1)


class TestBreaks:
    @pytest.fixture
    def price_list(self, tenant):
        return PriceListFactory(tenant=tenant)

    def items_url(self, price_list):
        return f"{LISTS}/{price_list.id}/items"

    def test_set_breaks_replaces_only_the_variants_sent(self, api, tenant, price_list, variant):
        other = VariantFactory(product__category__tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=other, price=D("9.99"))
        PriceListItemFactory(price_list=price_list, variant=variant, min_qty=5, price=D("1"))
        body = {
            "variants": [
                {
                    "variant": variant.id,
                    "breaks": [{"min_qty": 1, "price": "4.50"}, {"min_qty": 10, "price": "4.10"}],
                }
            ]
        }
        response = api.post(self.items_url(price_list), body)
        assert response.json() == {"variants_changed": 1}
        items = api.get(self.items_url(price_list)).json()
        assert {(i["variant"], i["min_qty"], i["price"]) for i in items} == {
            (variant.id, 1, "4.50"),
            (variant.id, 10, "4.10"),
            (other.id, 1, "9.99"),
        }
        event = AuditEvent.objects.get(action="pricing.price_list.prices_changed")
        assert event.data["changes"] == [
            {"sku": variant.sku, "from": "5+ 1.00", "to": "1+ 4.50, 10+ 4.10"}
        ]

    def test_empty_breaks_take_a_variant_off(self, api, price_list, variant):
        PriceListItemFactory(price_list=price_list, variant=variant)
        api.post(self.items_url(price_list), {"variants": [{"variant": variant.id, "breaks": []}]})
        assert not PriceListItem.objects.filter(price_list=price_list).exists()

    def test_saving_the_same_prices_changes_nothing(self, api, price_list, variant):
        PriceListItemFactory(price_list=price_list, variant=variant, price=D("4.50"))
        body = {"variants": [{"variant": variant.id, "breaks": [{"min_qty": 1, "price": "4.5"}]}]}
        assert api.post(self.items_url(price_list), body).json() == {"variants_changed": 0}
        assert not AuditEvent.objects.filter(action="pricing.price_list.prices_changed").exists()

    @pytest.mark.parametrize(
        "breaks",
        [
            [{"min_qty": 1, "price": "-1"}],
            [{"min_qty": 0, "price": "1"}],
            [{"min_qty": 1, "price": "1.005"}],
            [{"min_qty": 1, "price": "1"}, {"min_qty": 1, "price": "2"}],
        ],
    )
    def test_bad_breaks_are_refused(self, api, price_list, variant, breaks):
        body = {"variants": [{"variant": variant.id, "breaks": breaks}]}
        assert api.post(self.items_url(price_list), body).status_code == 400
        assert not PriceListItem.objects.exists()

    def test_archived_list_cannot_be_changed(self, api, tenant, variant):
        price_list = PriceListFactory(tenant=tenant, archived_at=timezone.now())
        body = {"variants": [{"variant": variant.id, "breaks": [{"min_qty": 1, "price": "1"}]}]}
        response = api.post(self.items_url(price_list), body)
        assert response.json()["code"] == "price_list_archived"

    def test_archived_variant_cannot_be_priced(self, api, tenant, price_list):
        archived = VariantFactory(product__category__tenant=tenant, archived_at=timezone.now())
        body = {"variants": [{"variant": archived.id, "breaks": [{"min_qty": 1, "price": "1"}]}]}
        assert api.post(self.items_url(price_list), body).status_code == 400


class TestGroups:
    def test_create_update_delete(self, api):
        group = api.post(GROUPS, {"name": "Hotels", "discount_percent": "8.5"}).json()
        assert group["discount_percent"] == "8.50"
        updated = api.patch(f"{GROUPS}/{group['id']}", {"discount_percent": "10"}).json()
        assert updated["discount_percent"] == "10.00"
        assert api.delete(f"{GROUPS}/{group['id']}").status_code == 204
        assert api.get(GROUPS).json() == []

    @pytest.mark.parametrize("percent", ["-1", "100.01", "abc"])
    def test_discount_must_be_0_to_100(self, api, percent):
        assert api.post(GROUPS, {"name": "X", "discount_percent": percent}).status_code == 400

    def test_cannot_delete_a_group_with_cafes(self, api, tenant):
        group = CustomerGroupFactory(tenant=tenant)
        CustomerPricingFactory(customer=CustomerFactory(tenant=tenant), group=group)
        response = api.delete(f"{GROUPS}/{group.id}")
        assert response.json()["code"] == "group_in_use"


class TestCafes:
    @pytest.fixture
    def customer(self, tenant):
        return CustomerFactory(tenant=tenant, business_name="Little Bean")

    def test_list_shows_assignment_and_override_count(self, api, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant, name="A")
        CustomerPricingFactory(customer=customer, price_list=price_list)
        OverrideFactory(customer=customer, variant=variant)
        row = api.get(CUSTOMERS).json()[0]
        assert row["business_name"] == "Little Bean"
        assert row["price_list"] == {"id": price_list.id, "name": "A", "archived": False}
        assert row["group"] is None
        assert row["override_count"] == 1

    def test_assign_and_unassign(self, api, tenant, customer):
        price_list = PriceListFactory(tenant=tenant)
        group = CustomerGroupFactory(tenant=tenant)
        url = f"{CUSTOMERS}/{customer.id}"
        data = api.patch(url, {"price_list": price_list.id, "group": group.id}).json()
        assert (data["price_list"]["id"], data["group"]["id"]) == (price_list.id, group.id)
        data = api.patch(url, {"price_list": None}).json()
        assert data["price_list"] is None
        assert data["group"]["id"] == group.id  # left out = kept
        assert AuditEvent.objects.filter(action="pricing.customer.assigned").count() == 2

    def test_archived_list_cannot_be_assigned(self, api, tenant, customer):
        archived = PriceListFactory(tenant=tenant, archived_at=timezone.now())
        response = api.patch(f"{CUSTOMERS}/{customer.id}", {"price_list": archived.id})
        assert response.status_code == 400

    def test_overrides(self, api, customer, variant):
        url = f"{CUSTOMERS}/{customer.id}/overrides"
        created = api.post(url, {"variant": variant.id, "price": "4.20"})
        assert created.status_code == 201
        assert created.json()["base_price"] == "6.50"
        # Posting again for the same variant changes the price rather than adding a second.
        api.post(url, {"variant": variant.id, "price": "4.00"})
        assert [o["price"] for o in api.get(url).json()] == ["4.00"]
        override_id = created.json()["id"]
        assert (
            api.patch(f"/api/v1/pricing/overrides/{override_id}", {"price": "3.90"}).json()["price"]
            == "3.90"
        )
        assert api.delete(f"/api/v1/pricing/overrides/{override_id}").status_code == 204
        assert not CustomerPriceOverride.objects.exists()
        actions = list(
            AuditEvent.objects.filter(action__startswith="pricing.override").values_list(
                "action", flat=True
            )
        )
        assert actions.count("pricing.override.set") == 3
        assert "pricing.override.removed" in actions

    def test_price_check(self, api, tenant, customer, variant):
        group = CustomerGroupFactory(tenant=tenant, name="Hotels", discount_percent=D("10"))
        CustomerPricingFactory(customer=customer, group=group)
        data = api.get(f"{CUSTOMERS}/{customer.id}/quote", variant=variant.id, qty=3).json()
        assert data["unit_price"] == "5.85"
        assert data["source"] == "group"
        assert data["label"] == "Hotels: 10% off"
        assert data["qty"] == 3

    def test_unverified_cafes_are_hidden(self, api, tenant):
        hidden = CustomerFactory(tenant=tenant, status="unverified")
        assert api.get(f"{CUSTOMERS}/{hidden.id}").status_code == 404


class TestTenantIsolation:
    """Wholesaler A's team can't see or use anything of wholesaler B's."""

    @pytest.fixture
    def theirs(self):
        other = TenantFactory()
        price_list = PriceListFactory(tenant=other)
        variant = VariantFactory(product__category__tenant=other)
        customer = CustomerFactory(tenant=other)
        return {
            "list": price_list,
            "item": PriceListItemFactory(price_list=price_list, variant=variant),
            "group": CustomerGroupFactory(tenant=other),
            "customer": customer,
            "variant": variant,
            "override": OverrideFactory(customer=customer, variant=variant),
        }

    def test_lists_show_only_our_own(self, api, theirs):
        assert api.get(LISTS).json() == []
        assert api.get(GROUPS).json() == []
        assert api.get(CUSTOMERS).json() == []

    def test_their_ids_are_not_found(self, api, theirs):
        for url in (
            f"{LISTS}/{theirs['list'].id}",
            f"{LISTS}/{theirs['list'].id}/items",
            f"{GROUPS}/{theirs['group'].id}",
            f"{CUSTOMERS}/{theirs['customer'].id}",
            f"{CUSTOMERS}/{theirs['customer'].id}/overrides",
        ):
            assert api.get(url).status_code == 404, url
        assert api.post(f"{LISTS}/{theirs['list'].id}/archive").status_code == 404
        assert (
            api.patch(f"/api/v1/pricing/overrides/{theirs['override'].id}", {"price": "0"})
        ).status_code == 404
        assert api.delete(f"{GROUPS}/{theirs['group'].id}").status_code == 404

    def test_their_variants_lists_and_groups_cannot_be_used(self, api, tenant, theirs):
        ours = PriceListFactory(tenant=tenant)
        body = {
            "variants": [
                {"variant": theirs["variant"].id, "breaks": [{"min_qty": 1, "price": "1"}]}
            ]
        }
        assert api.post(f"{LISTS}/{ours.id}/items", body).status_code == 400
        customer = CustomerFactory(tenant=tenant)
        url = f"{CUSTOMERS}/{customer.id}"
        assert api.patch(url, {"price_list": theirs["list"].id}).status_code == 400
        assert api.patch(url, {"group": theirs["group"].id}).status_code == 400
        response = api.post(f"{url}/overrides", {"variant": theirs["variant"].id, "price": "1"})
        assert response.status_code == 400
        response = api.get(f"{url}/quote", variant=theirs["variant"].id)
        assert response.status_code == 400
        # Nothing of theirs changed.
        theirs["item"].refresh_from_db()
        assert theirs["item"].price == D("5.00")
