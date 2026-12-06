"""Reads. Other apps (orders, standing, production) call these, never the models directly."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.db.models import Prefetch, Q, QuerySet

from common.time import sydney_datetime
from tenants.models import Tenant

from .models import Category, Product, Supplier, Variant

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
        .select_related("category", "supplier")
        .prefetch_related("variants")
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
        .prefetch_related("variants")
    )


def variants_for_admin(tenant: Tenant) -> QuerySet[Variant]:
    return Variant.objects.for_tenant(tenant).select_related("product")


def live_product_count(tenant: Tenant) -> int:
    """What counts toward the plan's "products" limit: everything not archived."""
    return Product.objects.for_tenant(tenant).filter(archived_at__isnull=True).count()


# --- Cafés ----------------------------------------------------------------------------------


def orderable_variants(tenant: Tenant) -> QuerySet[Variant]:
    """Variants a café may order right now: the variant, its product and its category are
    all switched on, and nothing is archived. Orders must check against this too."""
    return Variant.objects.for_tenant(tenant).filter(
        is_active=True,
        archived_at__isnull=True,
        product__is_active=True,
        product__archived_at__isnull=True,
        product__category__is_active=True,
    )


def browse(tenant: Tenant) -> QuerySet[Category]:
    """Active categories with their orderable products and variants, for the café portal."""
    variants = orderable_variants(tenant)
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
