"""Writes. Other apps may call these."""

from django.db import transaction

from .models import Plan, Tenant

DEFAULT_PLAN_CODE = "growth"


@transaction.atomic
def create_tenant(*, name: str, slug: str, plan_code: str = DEFAULT_PLAN_CODE, **details) -> Tenant:
    """Create a wholesaler. Runs the model validators (slug, ABN, colour) before saving."""
    tenant = Tenant(name=name, slug=slug, plan=Plan.objects.get(code=plan_code), **details)
    tenant.full_clean()
    tenant.save()
    return tenant


def update_ordering_settings(request, tenant: Tenant, data: dict) -> Tenant:
    """Ordering settings: the default cutoff (the last fallback after variant and category),
    delivery days, minimum order, payment terms and where new-order emails go."""
    from accounts import audit

    changes = {
        k: [str(getattr(tenant, k)), str(v)] for k, v in data.items() if getattr(tenant, k) != v
    }
    if changes:
        for field, value in data.items():
            setattr(tenant, field, value)
        tenant.save(update_fields=[*data, "updated_at"])
        audit.record(
            "tenant.ordering_settings.updated",
            tenant=tenant,
            actor=request.user,
            target=tenant,
            request=request,
            changes=changes,
        )
    return tenant


def update_landing(request, tenant: Tenant, data: dict) -> Tenant:
    """The public landing page's words. Audited with which fields changed (not the text)."""
    from accounts import audit

    changed = [k for k, v in data.items() if getattr(tenant, k) != v]
    if changed:
        for field in changed:
            setattr(tenant, field, data[field])
        tenant.full_clean()
        tenant.save(update_fields=[*changed, "updated_at"])
        audit.record(
            "tenant.landing.updated",
            tenant=tenant,
            actor=request.user,
            target=tenant,
            request=request,
            fields=changed,
        )
    return tenant


# What each uploadable picture may be. Sizes are generous for the person uploading; we shrink.
IMAGE_SPECS = {
    "logo": {"max_bytes": 2 * 1024 * 1024, "max_side": 512, "audit": "tenant.logo"},
    "landing_cover": {"max_bytes": 5 * 1024 * 1024, "max_side": 2400, "audit": "tenant.cover"},
}


def set_image(request, tenant: Tenant, field: str, upload) -> Tenant:
    """Replace the logo or cover photo with a clean copy of `upload` (common/images.py).
    Raises django ValidationError if it isn't an acceptable image."""
    from accounts import audit
    from common.images import store_image

    spec = IMAGE_SPECS[field]
    store_image(tenant, field, upload, max_bytes=spec["max_bytes"], max_side=spec["max_side"])
    audit.record(
        f"{spec['audit']}.updated",
        tenant=tenant,
        actor=request.user,
        target=tenant,
        request=request,
    )
    return tenant


def remove_image(request, tenant: Tenant, field: str) -> Tenant:
    from accounts import audit
    from common.images import clear_image

    if clear_image(tenant, field):
        audit.record(
            f"{IMAGE_SPECS[field]['audit']}.removed",
            tenant=tenant,
            actor=request.user,
            target=tenant,
            request=request,
        )
    return tenant


def update_branding(request, tenant: Tenant, data: dict) -> Tenant:
    from accounts import audit

    changes = {k: [getattr(tenant, k), v] for k, v in data.items() if getattr(tenant, k) != v}
    if changes:
        for field, value in data.items():
            setattr(tenant, field, value)
        tenant.full_clean()
        tenant.save(update_fields=[*data, "updated_at"])
        audit.record(
            "tenant.branding.updated",
            tenant=tenant,
            actor=request.user,
            target=tenant,
            request=request,
            changes=changes,
        )
    return tenant


def take_order_number(tenant: Tenant) -> int:
    """The next order number for this wholesaler (1001, 1002...). Locks the wholesaler's row
    until the surrounding transaction ends, so two orders at once never get the same number
    and a failed order doesn't leave a gap. Call inside transaction.atomic()."""
    from django.db.models import F

    locked = Tenant.objects.select_for_update().get(pk=tenant.pk)
    number = locked.next_order_number
    Tenant.objects.filter(pk=tenant.pk).update(next_order_number=F("next_order_number") + 1)
    return number
