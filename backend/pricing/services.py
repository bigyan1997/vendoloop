"""Writes. Every change is for one wholesaler, checked against the plan, and audit-logged.

Callers (views, the CSV import) pass objects already limited to the request's wholesaler;
the functions here check again wherever two objects meet (a list and a variant, a café and
a group), so a mistake upstream can't mix two wholesalers' data.
"""

from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts import audit
from common.errors import DomainError
from tenants.entitlements import require_within_limit
from tenants.models import Tenant

from .models import (
    CustomerGroup,
    CustomerPriceOverride,
    CustomerPricing,
    PriceList,
    PriceListItem,
)
from .selectors import live_price_list_count


class DuplicateName(DomainError):
    code = "duplicate_name"
    default_message = "That name is already used."


class PriceListArchived(DomainError):
    code = "price_list_archived"
    default_message = "This price list is archived. Restore it to change its prices."


class GroupInUse(DomainError):
    code = "group_in_use"
    default_message = "Move the customers in this group to another group before deleting it."


class NotArchived(DomainError):
    code = "not_archived"
    default_message = "This price list isn't archived."


class DuplicateBreak(DomainError):
    code = "duplicate_break"
    default_message = "Each quantity break for a product needs a different minimum quantity."


_CONSTRAINT_ERRORS = {
    "price_list_name_unique_live": "A price list with that name already exists.",
    "customer_group_name_unique": "A group with that name already exists.",
}


@contextmanager
def _friendly_integrity_errors():
    """Backstop for two saves at the same moment: turn the database's refusal into a message."""
    try:
        with transaction.atomic():
            yield
    except IntegrityError as error:
        for constraint, message in _CONSTRAINT_ERRORS.items():
            if constraint in str(error):
                raise DuplicateName(message) from error
        raise


def _same_tenant(*objects) -> None:
    tenants = {obj.tenant_id for obj in objects if obj is not None}
    if len(tenants) > 1:
        raise ValueError("These belong to different wholesalers.")


def _record(request, action, obj, **data):
    audit.record(action, tenant=obj.tenant, actor=request.user, target=obj, request=request, **data)


# --- Price lists ----------------------------------------------------------------------------


def _check_list_name_free(tenant, name: str, exclude=None):
    taken = PriceList.objects.for_tenant(tenant).filter(name__iexact=name, archived_at__isnull=True)
    if exclude is not None:
        taken = taken.exclude(pk=exclude.pk)
    if taken.exists():
        raise DuplicateName(f"A price list called “{name}” already exists.")


def create_price_list(request, tenant: Tenant, *, name: str) -> PriceList:
    require_within_limit(tenant, "price_lists", live_price_list_count(tenant) + 1)
    _check_list_name_free(tenant, name)
    with _friendly_integrity_errors():
        price_list = PriceList.objects.create(tenant=tenant, name=name)
    _record(request, "pricing.price_list.created", price_list, name=name)
    return price_list


def rename_price_list(request, price_list: PriceList, *, name: str) -> PriceList:
    if name == price_list.name:
        return price_list
    if price_list.archived_at is None:
        _check_list_name_free(price_list.tenant, name, exclude=price_list)
    old = price_list.name
    price_list.name = name
    with _friendly_integrity_errors():
        price_list.save(update_fields=["name", "updated_at"])
    _record(request, "pricing.price_list.renamed", price_list, changes={"name": [old, name]})
    return price_list


def archive_price_list(request, price_list: PriceList) -> PriceList:
    """Cafés on it keep the link (so a restore puts them back) but are priced as if it
    weren't there: group discount, then base price."""
    if price_list.archived_at is None:
        price_list.archived_at = timezone.now()
        price_list.save(update_fields=["archived_at", "updated_at"])
        _record(request, "pricing.price_list.archived", price_list)
    return price_list


def restore_price_list(request, price_list: PriceList) -> PriceList:
    if price_list.archived_at is None:
        raise NotArchived()
    tenant = price_list.tenant
    require_within_limit(tenant, "price_lists", live_price_list_count(tenant) + 1)
    _check_list_name_free(tenant, price_list.name, exclude=price_list)
    price_list.archived_at = None
    with _friendly_integrity_errors():
        price_list.save(update_fields=["archived_at", "updated_at"])
    _record(request, "pricing.price_list.restored", price_list)
    return price_list


@dataclass(frozen=True)
class VariantBreaks:
    """The complete set of breaks one variant should have on a list. Empty = take it off."""

    variant: object  # catalog.Variant
    breaks: list[tuple[int, Decimal]]  # (min_qty, price)


def set_breaks(request, price_list: PriceList, changes: list[VariantBreaks]) -> dict:
    """Replace the breaks of each variant named; variants not named stay as they are.

    All or nothing. Returns {"variants_changed": n}.
    """
    if price_list.archived_at is not None:
        raise PriceListArchived()
    tenant = price_list.tenant
    for change in changes:
        _same_tenant(price_list, change.variant)
        quantities = [min_qty for min_qty, _ in change.breaks]
        if len(set(quantities)) != len(quantities):
            raise DuplicateBreak(
                f"{change.variant.sku}: each break needs its own minimum quantity."
            )

    changed = []
    with transaction.atomic():
        for change in changes:
            current = {
                (item.min_qty, item.price)
                for item in PriceListItem.objects.for_tenant(tenant).filter(
                    price_list=price_list, variant=change.variant
                )
            }
            wanted = {(min_qty, price) for min_qty, price in change.breaks}
            if current == wanted:
                continue
            PriceListItem.objects.for_tenant(tenant).filter(
                price_list=price_list, variant=change.variant
            ).delete()
            PriceListItem.objects.bulk_create(
                PriceListItem(
                    tenant=tenant,
                    price_list=price_list,
                    variant=change.variant,
                    min_qty=min_qty,
                    price=price,
                )
                for min_qty, price in sorted(wanted)
            )
            changed.append(
                {
                    "sku": change.variant.sku,
                    "from": _breaks_text(current),
                    "to": _breaks_text(wanted),
                }
            )
    if changed:
        # One entry for the whole save, with every SKU's old and new prices.
        _record(request, "pricing.price_list.prices_changed", price_list, changes=changed)
    return {"variants_changed": len(changed)}


def _breaks_text(breaks) -> str:
    return ", ".join(f"{qty}+ {price}" for qty, price in sorted(breaks)) or "none"


# --- Customer groups ------------------------------------------------------------------------


def _check_group_name_free(tenant, name: str, exclude=None):
    taken = CustomerGroup.objects.for_tenant(tenant).filter(name__iexact=name)
    if exclude is not None:
        taken = taken.exclude(pk=exclude.pk)
    if taken.exists():
        raise DuplicateName(f"A group called “{name}” already exists.")


def create_group(request, tenant: Tenant, *, name: str, discount_percent: Decimal):
    _check_group_name_free(tenant, name)
    with _friendly_integrity_errors():
        group = CustomerGroup.objects.create(
            tenant=tenant, name=name, discount_percent=discount_percent
        )
    _record(request, "pricing.group.created", group, name=name, discount=str(discount_percent))
    return group


def update_group(request, group: CustomerGroup, data: dict) -> CustomerGroup:
    if "name" in data:
        _check_group_name_free(group.tenant, data["name"], exclude=group)
    changes = {
        key: [str(getattr(group, key)), str(value)]
        for key, value in data.items()
        if getattr(group, key) != value
    }
    if not changes:
        return group
    for key, value in data.items():
        setattr(group, key, value)
    with _friendly_integrity_errors():
        group.save()
    _record(request, "pricing.group.updated", group, changes=changes)
    return group


def delete_group(request, group: CustomerGroup) -> None:
    """Groups are settings, not history, so they can go, but only once no café is in one."""
    if CustomerPricing.objects.for_tenant(group.tenant).filter(group=group).exists():
        raise GroupInUse()
    _record(request, "pricing.group.deleted", group, name=group.name)
    group.delete()


# --- Which list and group a café is on ------------------------------------------------------

_UNSET = object()


def set_customer_pricing(request, customer, *, price_list=_UNSET, group=_UNSET) -> CustomerPricing:
    """Put a café on a price list and/or group. Pass None to take it off; leave an argument
    out to keep what it has."""
    _same_tenant(customer, None if price_list is _UNSET else price_list)
    _same_tenant(customer, None if group is _UNSET else group)
    if price_list not in (_UNSET, None) and price_list.archived_at is not None:
        raise PriceListArchived("That price list is archived. Choose a live one.")

    with transaction.atomic():
        row, _ = CustomerPricing.objects.select_for_update().get_or_create(
            customer=customer, defaults={"tenant": customer.tenant}
        )
        changes = {}
        for key, value in (("price_list", price_list), ("group", group)):
            if value is _UNSET:
                continue
            old = getattr(row, key)
            if old != value:
                changes[key] = [old.name if old else None, value.name if value else None]
                setattr(row, key, value)
        if changes:
            row.save()
    if changes:
        audit.record(
            "pricing.customer.assigned",
            tenant=customer.tenant,
            actor=request.user,
            target=customer,
            request=request,
            changes=changes,
        )
    return row


# --- Prices for one café --------------------------------------------------------------------


def set_override(request, customer, variant, *, price: Decimal) -> CustomerPriceOverride:
    _same_tenant(customer, variant)
    with transaction.atomic():
        override, created = CustomerPriceOverride.objects.select_for_update().get_or_create(
            customer=customer,
            variant=variant,
            defaults={"tenant": customer.tenant, "price": price},
        )
        old = None if created else override.price
        if not created and override.price != price:
            override.price = price
            override.save(update_fields=["price", "updated_at"])
    if created or old != price:
        audit.record(
            "pricing.override.set",
            tenant=customer.tenant,
            actor=request.user,
            target=customer,
            request=request,
            sku=variant.sku,
            changes={"price": [None if old is None else str(old), str(price)]},
        )
    return override


def delete_override(request, override: CustomerPriceOverride) -> None:
    audit.record(
        "pricing.override.removed",
        tenant=override.tenant,
        actor=request.user,
        target=override.customer,
        request=request,
        sku=override.variant.sku,
        price=str(override.price),
    )
    override.delete()
