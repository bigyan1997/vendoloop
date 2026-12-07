"""Writes. Every change is for one wholesaler, checked against the plan, and audit-logged."""

from contextlib import contextmanager

from django.db import IntegrityError, transaction
from django.db.models.functions import Lower
from django.utils import timezone

from accounts import audit
from common.errors import DomainError
from common.richtext import clean, doc_from_text, plain_text
from tenants.entitlements import require_within_limit
from tenants.models import Tenant

from .models import Category, PrivacyGroup, Product, Supplier, Variant
from .selectors import live_product_count
from .validators import PRODUCT_DESCRIPTION


class DuplicateName(DomainError):
    code = "duplicate_name"
    default_message = "That name is already used."


class DuplicateSku(DomainError):
    code = "duplicate_sku"
    default_message = "That SKU is already used by another product."


class NotArchived(DomainError):
    code = "not_archived"
    default_message = "This isn't archived."


# Which unique constraint failed -> the message to show. Backstop for two saves at once.
_CONSTRAINT_ERRORS = {
    "supplier_name_unique": DuplicateName("A supplier with that name already exists."),
    "category_name_unique": DuplicateName("A category with that name already exists."),
    "product_name_unique_live": DuplicateName("A product with that name already exists."),
    "variant_sku_unique": DuplicateSku(),
}


@contextmanager
def _friendly_integrity_errors():
    try:
        with transaction.atomic():
            yield
    except IntegrityError as error:
        for constraint, domain_error in _CONSTRAINT_ERRORS.items():
            if constraint in str(error):
                raise type(domain_error)(domain_error.message) from error
        raise


def _changes(obj, data: dict) -> dict:
    """{field: [old, new]} for the fields that really change. Values as text for the log."""
    changes = {}
    for field, new in data.items():
        old = getattr(obj, field)
        if old != new:
            changes[field] = [_text(old), _text(new)]
    return changes


def _text(value):
    if hasattr(value, "pk"):
        return value.pk
    if isinstance(value, dict):
        return "(formatted text)"  # rich text: the plain description shows the words
    return None if value is None else str(value)


def _apply(request, obj, data: dict, action: str):
    changes = _changes(obj, data)
    if not changes:
        return obj
    for field, value in data.items():
        setattr(obj, field, value)
    with _friendly_integrity_errors():
        obj.save()
    audit.record(
        action, tenant=obj.tenant, actor=request.user, target=obj, request=request, changes=changes
    )
    return obj


def _create(request, model, tenant: Tenant, data: dict, action: str):
    with _friendly_integrity_errors():
        obj = model.objects.create(tenant=tenant, **data)
    audit.record(action, tenant=tenant, actor=request.user, target=obj, request=request)
    return obj


# --- Suppliers and categories ---------------------------------------------------------------


def _check_name_free(model, tenant, name: str, *, exclude=None, label: str, **extra):
    taken = model.objects.for_tenant(tenant).filter(name__iexact=name, **extra)
    if exclude is not None:
        taken = taken.exclude(pk=exclude.pk)
    if taken.exists():
        raise DuplicateName(f"A {label} called “{name}” already exists.")


def create_supplier(request, tenant: Tenant, data: dict) -> Supplier:
    _check_name_free(Supplier, tenant, data["name"], label="supplier")
    return _create(request, Supplier, tenant, data, "catalog.supplier.created")


def update_supplier(request, supplier: Supplier, data: dict) -> Supplier:
    if "name" in data:
        _check_name_free(
            Supplier, supplier.tenant, data["name"], exclude=supplier, label="supplier"
        )
    return _apply(request, supplier, data, "catalog.supplier.updated")


def create_category(request, tenant: Tenant, data: dict) -> Category:
    _check_name_free(Category, tenant, data["name"], label="category")
    return _create(request, Category, tenant, data, "catalog.category.created")


def update_category(request, category: Category, data: dict) -> Category:
    if "name" in data:
        _check_name_free(
            Category, category.tenant, data["name"], exclude=category, label="category"
        )
    return _apply(request, category, data, "catalog.category.updated")


# --- Products -------------------------------------------------------------------------------


def _check_product_name_free(tenant, name: str, exclude=None):
    _check_name_free(
        Product, tenant, name, exclude=exclude, label="product", archived_at__isnull=True
    )


def _check_skus_free(tenant, skus: list[str], exclude=None):
    lowered = [sku.lower() for sku in skus]
    if len(set(lowered)) != len(lowered):
        raise DuplicateSku("Each variant needs its own SKU.")
    # Case-insensitive, and archived variants count: an old order's SKU must stay unique.
    clashes = (
        Variant.objects.for_tenant(tenant)
        .annotate(sku_lower=Lower("sku"))
        .filter(sku_lower__in=lowered)
    )
    if exclude is not None:
        clashes = clashes.exclude(pk=exclude.pk)
    clash = clashes.values_list("sku", flat=True).first()
    if clash:
        raise DuplicateSku(f"SKU {clash} is already used by another product.")


def _lock_tenant(tenant: Tenant) -> Tenant:
    """Lock the wholesaler's row so two requests at once can't both squeeze under the limit."""
    return Tenant.objects.select_for_update().get(pk=tenant.pk)


@transaction.atomic
def description_fields(*, rich: dict | None = None, text: str | None = None) -> dict:
    """A product's formatted description and its plain-text copy, kept in step.
    Give the formatted version (from the editor) or plain text (from a CSV file)."""
    doc = clean(rich, PRODUCT_DESCRIPTION) if rich is not None else doc_from_text(text or "")
    return {"description_rich": doc, "description": plain_text(doc)}


def create_product(request, tenant: Tenant, data: dict, variants: list[dict]) -> Product:
    tenant = _lock_tenant(tenant)
    require_within_limit(tenant, "products", live_product_count(tenant) + 1)
    data = dict(data)
    groups = data.pop("privacy_groups", [])
    _check_product_name_free(tenant, data["name"])
    _check_skus_free(tenant, [v["sku"] for v in variants])
    with _friendly_integrity_errors():
        product = Product.objects.create(tenant=tenant, **data)
        for variant in variants:
            Variant.objects.create(tenant=tenant, product=product, **variant)
    _check_same_tenant(tenant, groups)
    product.privacy_groups.set(groups)
    audit.record(
        "catalog.product.created",
        tenant=tenant,
        actor=request.user,
        target=product,
        request=request,
        skus=[v["sku"] for v in variants],
    )
    return product


@transaction.atomic
def update_product(request, product: Product, data: dict) -> Product:
    data = dict(data)
    groups = data.pop("privacy_groups", None)
    if "name" in data and product.archived_at is None:
        _check_product_name_free(product.tenant, data["name"], exclude=product)
    product = _apply(request, product, data, "catalog.product.updated")
    if groups is not None:
        set_product_privacy_groups(request, product, groups)
    return product


# --- Privacy groups (who can see which products) --------------------------------------------


class PrivacyGroupInUse(DomainError):
    code = "privacy_group_in_use"
    default_message = (
        "Some products are restricted to this group. Take it off those products first, "
        "so they don't suddenly become visible to every café."
    )


def _check_same_tenant(tenant: Tenant, objects) -> None:
    # Serializers only accept this wholesaler's ids; this is the second lock on the door.
    if any(obj.tenant_id != tenant.pk for obj in objects):
        raise ValueError("Cross-tenant relation refused.")


def _ids(objects) -> list[int]:
    return sorted(obj.pk for obj in objects)


def set_product_privacy_groups(request, product: Product, groups) -> Product:
    """Empty = every café sees it. Otherwise only cafés in one of these groups."""
    _check_same_tenant(product.tenant, groups)
    before = _ids(product.privacy_groups.all())
    after = _ids(groups)
    if before != after:
        product.privacy_groups.set(groups)
        audit.record(
            "catalog.product.privacy_changed", tenant=product.tenant, actor=request.user,
            target=product, request=request, changes={"privacy_groups": [before, after]},
        )  # fmt: skip
    return product


def create_privacy_group(request, tenant: Tenant, *, name: str) -> PrivacyGroup:
    name = name.strip()
    _check_name_free(PrivacyGroup, tenant, name, label="privacy group")
    return _create(request, PrivacyGroup, tenant, {"name": name}, "catalog.privacy_group.created")


def rename_privacy_group(request, group: PrivacyGroup, *, name: str) -> PrivacyGroup:
    name = name.strip()
    _check_name_free(PrivacyGroup, group.tenant, name, exclude=group, label="privacy group")
    return _apply(request, group, {"name": name}, "catalog.privacy_group.renamed")


def delete_privacy_group(request, group: PrivacyGroup) -> None:
    if group.products.exists():
        raise PrivacyGroupInUse()
    audit.record(
        "catalog.privacy_group.deleted", tenant=group.tenant, actor=request.user,
        target=group, request=request, name=group.name,
    )  # fmt: skip
    group.delete()


def set_customer_privacy_groups(request, customer, groups) -> None:
    """Which privacy groups one café is in. `customer` comes from accounts' selectors."""
    _check_same_tenant(customer.tenant, groups)
    tenant_groups = PrivacyGroup.objects.for_tenant(customer.tenant)
    before = _ids(tenant_groups.filter(customers=customer))
    after = _ids(groups)
    if before == after:
        return
    with transaction.atomic():
        for group in tenant_groups.filter(pk__in=set(before) - set(after)):
            group.customers.remove(customer)
        for group in groups:
            group.customers.add(customer)
    audit.record(
        "catalog.customer.privacy_changed", tenant=customer.tenant, actor=request.user,
        target=customer, request=request, changes={"privacy_groups": [before, after]},
    )  # fmt: skip


PRODUCT_IMAGE = {"max_bytes": 5 * 1024 * 1024, "max_side": 1200}


def set_product_image(request, product: Product, upload) -> Product:
    """Replace the product's photo with a clean copy (common/images.py).
    Raises django ValidationError if it isn't an acceptable image."""
    from common.images import store_image

    store_image(product, "image", upload, **PRODUCT_IMAGE)
    audit.record(
        "catalog.product.image_updated",
        tenant=product.tenant,
        actor=request.user,
        target=product,
        request=request,
    )
    return product


def remove_product_image(request, product: Product) -> Product:
    from common.images import clear_image

    if clear_image(product, "image"):
        audit.record(
            "catalog.product.image_removed",
            tenant=product.tenant,
            actor=request.user,
            target=product,
            request=request,
        )
    return product


def archive_product(request, product: Product) -> Product:
    if product.archived_at is None:
        product.archived_at = timezone.now()
        product.save(update_fields=["archived_at", "updated_at"])
        audit.record(
            "catalog.product.archived",
            tenant=product.tenant,
            actor=request.user,
            target=product,
            request=request,
        )
    return product


@transaction.atomic
def restore_product(request, product: Product) -> Product:
    if product.archived_at is None:
        raise NotArchived()
    tenant = _lock_tenant(product.tenant)
    require_within_limit(tenant, "products", live_product_count(tenant) + 1)
    _check_product_name_free(tenant, product.name)
    product.archived_at = None
    with _friendly_integrity_errors():
        product.save(update_fields=["archived_at", "updated_at"])
    audit.record(
        "catalog.product.restored",
        tenant=tenant,
        actor=request.user,
        target=product,
        request=request,
    )
    return product


# --- Variants -------------------------------------------------------------------------------


def add_variant(request, product: Product, data: dict) -> Variant:
    _check_skus_free(product.tenant, [data["sku"]])
    with _friendly_integrity_errors():
        variant = Variant.objects.create(tenant=product.tenant, product=product, **data)
    audit.record(
        "catalog.variant.created",
        tenant=product.tenant,
        actor=request.user,
        target=variant,
        request=request,
        sku=variant.sku,
    )
    return variant


def update_variant(request, variant: Variant, data: dict) -> Variant:
    if "sku" in data:
        _check_skus_free(variant.tenant, [data["sku"]], exclude=variant)
    # TODO(phase1): clear cached prices for this variant once pricing caches them.
    return _apply(request, variant, data, "catalog.variant.updated")


def archive_variant(request, variant: Variant) -> Variant:
    if variant.archived_at is None:
        variant.archived_at = timezone.now()
        variant.save(update_fields=["archived_at", "updated_at"])
        audit.record(
            "catalog.variant.archived",
            tenant=variant.tenant,
            actor=request.user,
            target=variant,
            request=request,
        )
    return variant


def restore_variant(request, variant: Variant) -> Variant:
    if variant.archived_at is None:
        raise NotArchived()
    variant.archived_at = None
    variant.save(update_fields=["archived_at", "updated_at"])
    audit.record(
        "catalog.variant.restored",
        tenant=variant.tenant,
        actor=request.user,
        target=variant,
        request=request,
    )
    return variant
