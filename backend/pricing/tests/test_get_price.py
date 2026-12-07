"""get_price(): override → price list (best break) → group discount → base price."""

from decimal import Decimal

import pytest
from django.utils import timezone

from accounts.tests.factories import CustomerFactory
from catalog.tests.factories import VariantFactory
from pricing.selectors import Source, get_price, group_price, prices_for
from pricing.tests.factories import (
    CustomerGroupFactory,
    CustomerPricingFactory,
    OverrideFactory,
    PriceListFactory,
    PriceListItemFactory,
)
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def tenant():
    return TenantFactory()


@pytest.fixture
def customer(tenant):
    return CustomerFactory(tenant=tenant)


@pytest.fixture
def variant(tenant):
    return VariantFactory(product__category__tenant=tenant, base_price=D("6.50"))


def on_list(customer, price_list=None, group=None):
    return CustomerPricingFactory(customer=customer, price_list=price_list, group=group)


class TestOrder:
    def test_base_price_when_nothing_is_set_up(self, customer, variant):
        price = get_price(customer, variant)
        assert (price.unit_price, price.source) == (D("6.50"), Source.BASE)

    def test_group_discount_off_base_price(self, tenant, customer, variant):
        on_list(customer, group=CustomerGroupFactory(tenant=tenant, discount_percent=D("10")))
        price = get_price(customer, variant)
        assert (price.unit_price, price.source) == (D("5.85"), Source.GROUP)

    def test_price_list_beats_group(self, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant, name="Wholesale A")
        PriceListItemFactory(price_list=price_list, variant=variant, price=D("5.20"))
        on_list(customer, price_list, CustomerGroupFactory(tenant=tenant))
        price = get_price(customer, variant)
        assert (price.unit_price, price.source, price.label) == (
            D("5.20"),
            Source.PRICE_LIST,
            "Wholesale A",
        )

    def test_override_beats_everything(self, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=variant, price=D("5.20"))
        on_list(customer, price_list, CustomerGroupFactory(tenant=tenant))
        OverrideFactory(customer=customer, variant=variant, price=D("4.95"))
        price = get_price(customer, variant, qty=50)
        assert (price.unit_price, price.source) == (D("4.95"), Source.OVERRIDE)
        assert price.breaks == ()  # a flat price: no breaks shown

    def test_group_and_list_do_not_stack(self, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=variant, price=D("5.00"))
        on_list(customer, price_list, CustomerGroupFactory(tenant=tenant, discount_percent=50))
        assert get_price(customer, variant).unit_price == D("5.00")

    def test_variant_not_on_the_list_falls_through_to_group(self, tenant, customer, variant):
        on_list(
            customer,
            PriceListFactory(tenant=tenant),
            CustomerGroupFactory(tenant=tenant, discount_percent=D("20")),
        )
        price = get_price(customer, variant)
        assert (price.unit_price, price.source) == (D("5.20"), Source.GROUP)

    def test_another_cafes_override_does_not_apply(self, tenant, customer, variant):
        OverrideFactory(customer=CustomerFactory(tenant=tenant), variant=variant, price=D("1"))
        assert get_price(customer, variant).source == Source.BASE


class TestQuantityBreaks:
    @pytest.fixture
    def price_list(self, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant, name="Wholesale A")
        for min_qty, price in ((1, "4.50"), (10, "4.10"), (50, "3.90")):
            PriceListItemFactory(
                price_list=price_list, variant=variant, min_qty=min_qty, price=D(price)
            )
        on_list(customer, price_list)
        return price_list

    @pytest.mark.parametrize(
        "qty, expected, label",
        [
            (1, "4.50", "Wholesale A"),
            (9, "4.50", "Wholesale A"),
            (10, "4.10", "Wholesale A (10+)"),
            (49, "4.10", "Wholesale A (10+)"),
            (50, "3.90", "Wholesale A (50+)"),
            (500, "3.90", "Wholesale A (50+)"),
        ],
    )
    def test_biggest_break_reached_wins(self, price_list, customer, variant, qty, expected, label):
        price = get_price(customer, variant, qty)
        assert (price.unit_price, price.label) == (D(expected), label)
        assert [b.min_qty for b in price.breaks] == [1, 10, 50]

    def test_below_the_first_break_falls_through(self, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=variant, min_qty=10, price=D("4"))
        on_list(customer, price_list, CustomerGroupFactory(tenant=tenant, discount_percent=10))
        assert get_price(customer, variant, 9).source == Source.GROUP
        assert get_price(customer, variant, 10).source == Source.PRICE_LIST

    def test_quantity_must_be_at_least_one(self, customer, variant):
        with pytest.raises(ValueError):
            get_price(customer, variant, 0)


class TestArchivedList:
    def test_cafes_on_an_archived_list_fall_back(self, tenant, customer, variant):
        price_list = PriceListFactory(tenant=tenant, archived_at=timezone.now())
        PriceListItemFactory(price_list=price_list, variant=variant, price=D("1.00"))
        on_list(customer, price_list, CustomerGroupFactory(tenant=tenant, discount_percent=10))
        price = get_price(customer, variant)
        assert (price.unit_price, price.source) == (D("5.85"), Source.GROUP)


class TestRounding:
    @pytest.mark.parametrize(
        "base, percent, expected",
        [
            ("6.50", "10", "5.85"),
            ("3.33", "12.5", "2.91"),  # 2.91375 -> 2.91
            ("0.05", "50", "0.03"),  # 0.025 rounds half up
            ("10.00", "0", "10.00"),
            ("10.00", "100", "0.00"),
            ("19.99", "33.33", "13.33"),  # 13.3273... -> 13.33
        ],
    )
    def test_group_price_rounds_to_the_cent_half_up(self, base, percent, expected):
        assert group_price(D(base), D(percent)) == D(expected)


class TestManyAtOnce:
    def test_prices_for_matches_get_price(self, tenant, customer):
        variants = [VariantFactory(product__category__tenant=tenant) for _ in range(3)]
        price_list = PriceListFactory(tenant=tenant)
        PriceListItemFactory(price_list=price_list, variant=variants[0], price=D("3"))
        OverrideFactory(customer=customer, variant=variants[1], price=D("2"))
        on_list(customer, price_list)
        bulk = prices_for(customer, variants)
        for variant in variants:
            assert bulk[variant.pk] == get_price(customer, variant)

    def test_query_count_does_not_grow_with_variants(
        self, tenant, customer, django_assert_max_num_queries
    ):
        variants = [VariantFactory(product__category__tenant=tenant) for _ in range(30)]
        on_list(customer, PriceListFactory(tenant=tenant))
        assert customer.tenant  # loaded already, as it is in a request
        with django_assert_max_num_queries(3):
            prices_for(customer, variants)


class TestTenantIsolation:
    def test_another_wholesalers_variant_is_refused(self, customer):
        other = VariantFactory(product__category__tenant=TenantFactory())
        with pytest.raises(ValueError):
            get_price(customer, other)
