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
    """The wholesaler-wide default cutoff (the last fallback after variant and category)."""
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
