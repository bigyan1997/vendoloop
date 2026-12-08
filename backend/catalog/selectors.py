"""Reads. Other apps (orders, standing, production) call these, never the models directly."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db.models import Count, Prefetch, Q, QuerySet

from common.time import sydney_datetime
from tenants.models import Tenant

from .models import Category, PrivacyGroup, Product, Supplier, Variant

# --- Cutoffs --------------------------------------------------------------------------------


@dataclass(frozen=True)
class CutoffRule:
    days_before: int
    at: time
    source: str  # "variant", "category" or "tenant": where the rule came from


def cutoff_rule(variant: Variant) -> CutoffRule:
    """The variant's own cutoff, else its category's, else the wholesaler's default."""
    if variant.cutoff_days_before is not None:
        return CutoffRule(variant.cutoff_days_before, variant.cutoff_time, "variant")
    category = variant.product.category
    if category.cutoff_days_before is not None:
        return CutoffRule(category.cutoff_days_before, category.cutoff_time, "category")
    tenant = category.tenant
    return CutoffRule(tenant.default_cutoff_days_before, tenant.default_cutoff_time, "tenant")


def lock_at(variant: Variant, delivery_date: date) -> datetime:
    """When this variant's quantity locks for a delivery date, in Sydney time.

    lock_at = (delivery_date - days_before) at cutoff time. After it, a café can't add the
    variant for that date or change its quantity (enforced in orders/standing services).
    """
    rule = cutoff_rule(variant)
    return sydney_datetime(delivery_date - timedelta(days=rule.days_before), rule.at)


# --- Wholesaler admin -----------------------------------------------------------------------


def suppliers_for_admin(tenant: Tenant) -> QuerySet[Supplier]:
    return Supplier.objects.for_tenant(tenant)


def categories_for_admin(tenant: Tenant) -> QuerySet[Category]:
    return Category.objects.for_tenant(tenant)


def products_for_admin(
    tenant: Tenant, *, archived: bool = False, category_id=None, search: str = ""
) -> QuerySet[Product]:
    products = (
        Product.objects.for_tenant(tenant)
        .filter(archived_at__isnull=not archived)
        .select_related("category__tenant", "supplier")  # cutoffs fall back to the tenant
        .prefetch_related("variants", "privacy_groups")
    )
    if category_id:
        products = products.filter(category_id=category_id)
    if search:
        products = products.filter(
            Q(name__icontains=search) | Q(variants__sku__icontains=search)
        ).distinct()
    return products


def any_product(tenant: Tenant) -> QuerySet[Product]:
    """Live and archived, e.g. to restore one."""
    return (
        Product.objects.for_tenant(tenant)
        .select_related("category", "supplier")
        .prefetch_related("variants", "privacy_groups")
    )


def product_counts(tenant: Tenant) -> dict:
    """For the dashboard: {"showing": n, "hidden": n, "archived": n}."""
    counts = Product.objects.for_tenant(tenant).aggregate(
        showing=Count("pk", filter=Q(archived_at__isnull=True, is_active=True)),
        hidden=Count("pk", filter=Q(archived_at__isnull=True, is_active=False)),
        archived=Count("pk", filter=Q(archived_at__isnull=False)),
    )
    return counts


def privacy_groups_for_admin(tenant: Tenant) -> QuerySet[PrivacyGroup]:
    """With how many live products are restricted to each, and which cafés are in it."""
    return (
        PrivacyGroup.objects.for_tenant(tenant)
        .annotate(
            product_count=Count(
                "products", filter=Q(products__archived_at__isnull=True), distinct=True
            )
        )
        .prefetch_related("customers")
    )


def privacy_group_ids_for(customer) -> list[int]:
    return list(
        PrivacyGroup.objects.for_tenant(customer.tenant)
        .filter(customers=customer)
        .values_list("pk", flat=True)
    )


def variants_for_admin(tenant: Tenant) -> QuerySet[Variant]:
    return Variant.objects.for_tenant(tenant).select_related("product")


def live_product_count(tenant: Tenant) -> int:
    """What counts toward the plan's "products" limit: everything not archived."""
    return Product.objects.for_tenant(tenant).filter(archived_at__isnull=True).count()


# --- Cafés ----------------------------------------------------------------------------------


def orderable_variants(tenant: Tenant, customer) -> QuerySet[Variant]:
    """Variants this café may order right now: the variant, its product and its category are
    all switched on, nothing is archived, and the product isn't restricted to privacy groups
    the café isn't in. Orders must check against this too."""
    visible = Product.objects.for_tenant(tenant).filter(
        Q(privacy_groups__isnull=True) | Q(privacy_groups__customers=customer)
    )
    return Variant.objects.for_tenant(tenant).filter(
        is_active=True,
        archived_at__isnull=True,
        product__is_active=True,
        product__archived_at__isnull=True,
        product__category__is_active=True,
        product__in=visible,
    )


def browse(tenant: Tenant, customer) -> QuerySet[Category]:
    """Active categories with the products and variants this café can order."""
    # Each variant's cutoff rule falls back to its category and the wholesaler: fetch them
    # in the same query.
    variants = orderable_variants(tenant, customer).select_related("product__category__tenant")
    products = (
        Product.objects.for_tenant(tenant)
        .filter(variants__in=variants)
        .distinct()
        .prefetch_related(Prefetch("variants", queryset=variants, to_attr="orderable"))
    )
    return (
        Category.objects.for_tenant(tenant)
        .filter(is_active=True, products__in=products)
        .distinct()
        .prefetch_related(Prefetch("products", queryset=products, to_attr="orderable"))
    )
