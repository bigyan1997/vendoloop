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


# What cutoff_rule() reads, to select_related on variants (no query per variant).
CUTOFF_RELATED = ("product__category__tenant", "product__category__parent__parent")


def cutoff_rule(variant: Variant) -> CutoffRule:
    """The variant's own cutoff, else its category's, else the nearest parent category's,
    else the wholesaler's default."""
    if variant.cutoff_days_before is not None:
        return CutoffRule(variant.cutoff_days_before, variant.cutoff_time, "variant")
    category = variant.product.category
    for level in [category, *category.ancestors()]:
        if level.cutoff_days_before is not None:
            return CutoffRule(level.cutoff_days_before, level.cutoff_time, "category")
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
    return Category.objects.for_tenant(tenant).select_related("parent__parent")


def in_tree(category_id, prefix: str = "") -> Q:
    """This category or any category under it (the tree is MAX_CATEGORY_DEPTH deep)."""
    return (
        Q(**{f"{prefix}id": category_id})
        | Q(**{f"{prefix}parent_id": category_id})
        | Q(**{f"{prefix}parent__parent_id": category_id})
    )


def live_category(prefix: str = "") -> Q:
    """Switched on, and so is every category above it."""
    return (
        Q(**{f"{prefix}is_active": True})
        & (Q(**{f"{prefix}parent__isnull": True}) | Q(**{f"{prefix}parent__is_active": True}))
        & (
            Q(**{f"{prefix}parent__parent__isnull": True})
            | Q(**{f"{prefix}parent__parent__is_active": True})
        )
    )


def products_for_admin(
    tenant: Tenant, *, archived: bool = False, category_id=None, search: str = ""
) -> QuerySet[Product]:
    products = (
        Product.objects.for_tenant(tenant)
        .filter(archived_at__isnull=not archived)
        # Cutoffs fall back to parent categories and the tenant: fetched in the same query.
        .select_related("category__tenant", "category__parent__parent", "supplier")
        .prefetch_related("variants", "privacy_groups", "extra_categories")
    )
    if category_id:  # the category and everything under it, as the main category
        products = products.filter(in_tree(category_id, "category__"))
    if search:
        products = products.filter(
            Q(name__icontains=search) | Q(variants__sku__icontains=search)
        ).distinct()
    return products


def any_product(tenant: Tenant) -> QuerySet[Product]:
    """Live and archived, e.g. to restore one."""
    return (
        Product.objects.for_tenant(tenant)
        .select_related("category__tenant", "category__parent__parent", "supplier")
        .prefetch_related("variants", "privacy_groups", "extra_categories")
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
    """Variants this café may order right now: the variant, its product and its (main)
    category, with every category above it, are all switched on, nothing is archived, and
    the product isn't restricted to privacy groups the café isn't in. Orders must check
    against this too."""
    visible = Product.objects.for_tenant(tenant).filter(
        Q(privacy_groups__isnull=True) | Q(privacy_groups__customers=customer)
    )
    return _switched_on(tenant).filter(product__in=visible)


def _switched_on(tenant: Tenant) -> QuerySet[Variant]:
    """Variants some customer could order: switched on and not archived, nor their product
    or category. Privacy groups aren't applied here."""
    return Variant.objects.for_tenant(tenant).filter(
        live_category("product__category__"),
        is_active=True,
        archived_at__isnull=True,
        product__is_active=True,
        product__archived_at__isnull=True,
    )


def browse(tenant: Tenant, customer) -> list[Category]:
    """The categories this café can browse, each with the products it can order there."""
    return _catalogue(tenant, orderable_variants(tenant, customer))


def browse_preview(tenant: Tenant) -> list[Category]:
    """The catalogue for the wholesaler's team: everything any customer could see, products
    for some customers only included (`privacy_groups` prefetched to flag them)."""
    return _catalogue(tenant, _switched_on(tenant), preview=True)


def _catalogue(tenant: Tenant, variants: QuerySet[Variant], preview=False) -> list[Category]:
    """Categories in tree order (each parent before its children, siblings by sort order),
    each with `orderable`: the products in it, by main or extra category, each with its
    orderable variants in `orderable`. A parent with no products of its own is included when
    something under it has some, so the tree can be drawn; empty branches are left out."""
    variants = variants.select_related(*CUTOFF_RELATED)
    products = (
        Product.objects.for_tenant(tenant)
        .filter(variants__in=variants)
        .distinct()
        .prefetch_related(
            Prefetch("variants", queryset=variants, to_attr="orderable"), "extra_categories"
        )
    )
    if preview:
        products = products.prefetch_related("privacy_groups")
    categories = {c.pk: c for c in Category.objects.for_tenant(tenant).filter(live_category())}
    for category in categories.values():
        category.orderable = []
    for product in products:
        ids = [product.category_id, *(c.pk for c in product.extra_categories.all())]
        for category_id in dict.fromkeys(ids):  # once each, main category first
            if category_id in categories:
                categories[category_id].orderable.append(product)

    keep = set()
    for category in categories.values():
        node = category if category.orderable else None
        while node is not None and node.pk not in keep:
            keep.add(node.pk)
            node = categories.get(node.parent_id)
    children: dict = {}
    for category in categories.values():  # already in sort order
        if category.pk in keep:
            children.setdefault(category.parent_id, []).append(category)
    ordered: list[Category] = []

    def walk(parent_id):
        for category in children.get(parent_id, []):
            ordered.append(category)
            walk(category.pk)

    walk(None)
    return ordered
