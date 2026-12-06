"""Reads. Other apps may call these."""

from .models import Tenant


def get_active_tenant_by_slug(slug: str) -> Tenant | None:
    return Tenant.objects.select_related("plan").filter(slug=slug, is_active=True).first()


def tenant_config(tenant: Tenant) -> dict:
    """What the frontend needs on load: branding and which features to show or lock."""
    return {
        "name": tenant.name,
        "slug": tenant.slug,
        "logo_url": tenant.logo_url or None,
        "brand_color": tenant.brand_color or None,
        "plan": {"code": tenant.plan.code, "name": tenant.plan.name},
        "features": tenant.plan.features,
    }
