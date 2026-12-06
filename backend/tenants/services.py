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
