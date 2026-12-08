"""Reads. Other apps (orders, standing, catalog's café browse) call these for prices.

get_price() is the one rule for "what does this café pay?". prices_for() is the same rule for
many variants at once (one query per source instead of one per variant).

TODO(standing): cache results in Redis per (tenant, customer, variant) once Redis is added,
cleared whenever a list, item, group, assignment or override changes. Without Redis it's
3–4 small indexed queries, which is fine for now.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.db.models import Count, QuerySet

from common.money import to_money
from tenants.models import Tenant

from .models import (
    CustomerGroup,
    CustomerPriceOverride,
    CustomerPricing,
    PriceList,
    PriceListItem,
)

HUNDRED = Decimal("100")


class Source:
    OVERRIDE = "override"
    PRICE_LIST = "price_list"
    GROUP = "group"
    BASE = "base"


@dataclass(frozen=True)
class Break:
    min_qty: int
    price: Decimal


@dataclass(frozen=True)
class Price:
    """A café's unit price (ex GST) for one variant at one quantity, and why."""

    unit_price: Decimal
    source: str  # one of Source
    label: str  # for people: "Price for this customer", "Wholesale A (10+)", "Hotels: 8% off"
    base_price: Decimal
    # The café's price list breaks for this variant (only when no override applies), so the
    # portal can say "10+ for $4.10 each".
    breaks: tuple[Break, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class _Setup:
    price_list: PriceList | None
    group: CustomerGroup | None


def _setup(customer) -> _Setup:
    row = (
        CustomerPricing.objects.for_tenant(customer.tenant)
        .filter(customer=customer)
        .select_related("price_list", "group")
        .first()
    )
    if row is None:
        return _Setup(None, None)
    live_list = row.price_list if row.price_list and row.price_list.archived_at is None else None
    return _Setup(live_list, row.group)


def _check_same_tenant(customer, variants) -> None:
    # A café can only ever be priced for its own wholesaler's products.
    if any(v.tenant_id != customer.tenant_id for v in variants):
        raise ValueError("Variant and customer belong to different wholesalers.")


def group_price(base_price: Decimal, discount_percent: Decimal) -> Decimal:
    """Base price less the group's %, rounded to the cent (half up)."""
    return to_money(base_price * (HUNDRED - discount_percent) / HUNDRED)


def base_prices(variants) -> dict[int, Price]:
    """{variant id: Price} at the base price: what the team's catalogue preview shows."""
    return {
        v.pk: Price(unit_price=v.base_price, source=Source.BASE, label="Base price",
                    base_price=v.base_price)
        for v in variants
    }  # fmt: skip


def prices_for(customer, variants, qty: int = 1) -> dict[int, Price]:
    """{variant id: Price} for this café, all at the same quantity."""
    if qty < 1:
        raise ValueError("Quantity must be at least 1.")
    variants = list(variants)
    if not variants:
        return {}
    _check_same_tenant(customer, variants)
    tenant = customer.tenant
    ids = [v.pk for v in variants]
    setup = _setup(customer)

    overrides = dict(
        CustomerPriceOverride.objects.for_tenant(tenant)
        .filter(customer=customer, variant_id__in=ids)
        .values_list("variant_id", "price")
    )
    breaks: dict[int, list[Break]] = defaultdict(list)
    if setup.price_list is not None:
        items = (
            PriceListItem.objects.for_tenant(tenant)
            .filter(price_list=setup.price_list, variant_id__in=ids)
            .order_by("variant_id", "min_qty")
            .values_list("variant_id", "min_qty", "price")
        )
        for variant_id, min_qty, price in items:
            breaks[variant_id].append(Break(min_qty, price))

    result = {}
    for variant in variants:
        result[variant.pk] = _price_one(variant, qty, setup, overrides, breaks[variant.pk])
    return result


def _price_one(variant, qty, setup: _Setup, overrides, breaks: list[Break]) -> Price:
    base = variant.base_price
    if variant.pk in overrides:
        return Price(overrides[variant.pk], Source.OVERRIDE, "Price for this customer", base)

    # The biggest break the quantity reaches ("best" = the one meant for this order size).
    reached = [b for b in breaks if b.min_qty <= qty]
    if reached:
        best = reached[-1]  # breaks are sorted by min_qty
        label = setup.price_list.name
        if best.min_qty > 1:
            label = f"{label} ({best.min_qty}+)"
        return Price(best.price, Source.PRICE_LIST, label, base, tuple(breaks))

    if setup.group is not None:
        percent = setup.group.discount_percent
        return Price(
            group_price(base, percent),
            Source.GROUP,
            f"{setup.group.name}: {percent.normalize():f}% off",
            base,
            tuple(breaks),
        )
    return Price(base, Source.BASE, "Base price", base, tuple(breaks))


def get_price(customer, variant, qty: int = 1) -> Price:
    """What this café pays per unit (ex GST) for `qty` of `variant`. See models.py for the order."""
    return prices_for(customer, [variant], qty)[variant.pk]


# --- Wholesaler admin -----------------------------------------------------------------------


def any_price_list(tenant: Tenant) -> QuerySet[PriceList]:
    """Live and archived, with how many variants are priced and how many cafés use it."""
    return PriceList.objects.for_tenant(tenant).annotate(
        variant_count=Count("items__variant", distinct=True),
        customer_count=Count("assignments", distinct=True),
    )


def price_lists_for_admin(tenant: Tenant, *, archived: bool = False) -> QuerySet[PriceList]:
    return any_price_list(tenant).filter(archived_at__isnull=not archived)


def live_price_list_count(tenant: Tenant) -> int:
    """What counts toward the plan's "price_lists" limit: lists that aren't archived."""
    return PriceList.objects.for_tenant(tenant).filter(archived_at__isnull=True).count()


def price_list_items(price_list: PriceList) -> QuerySet[PriceListItem]:
    return PriceListItem.objects.for_tenant(price_list.tenant).filter(price_list=price_list)


def groups_for_admin(tenant: Tenant) -> QuerySet[CustomerGroup]:
    return CustomerGroup.objects.for_tenant(tenant).annotate(
        customer_count=Count("assignments", distinct=True)
    )


def pricing_by_customer(tenant: Tenant, customer_ids) -> dict[int, CustomerPricing]:
    rows = (
        CustomerPricing.objects.for_tenant(tenant)
        .filter(customer_id__in=customer_ids)
        .select_related("price_list", "group")
    )
    return {row.customer_id: row for row in rows}


def override_counts(tenant: Tenant, customer_ids) -> dict[int, int]:
    rows = (
        CustomerPriceOverride.objects.for_tenant(tenant)
        .filter(customer_id__in=customer_ids)
        .values("customer_id")
        .annotate(n=Count("id"))
    )
    return {row["customer_id"]: row["n"] for row in rows}


def overrides_for(customer) -> QuerySet[CustomerPriceOverride]:
    return (
        CustomerPriceOverride.objects.for_tenant(customer.tenant)
        .filter(customer=customer)
        .select_related("variant__product")
        .order_by("variant__product__name", "variant__name")
    )


def any_override(tenant: Tenant) -> QuerySet[CustomerPriceOverride]:
    return CustomerPriceOverride.objects.for_tenant(tenant).select_related("variant__product")


def customers_on_price_list(price_list: PriceList):
    return (
        CustomerPricing.objects.for_tenant(price_list.tenant)
        .filter(price_list=price_list)
        .values_list("customer_id", flat=True)
    )
