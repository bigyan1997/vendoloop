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


def tenant_url(tenant: Tenant, path: str = "/") -> str:
    """Full address of a page on a wholesaler's site, for links in emails."""
    from django.conf import settings

    return settings.TENANT_URL_TEMPLATE.format(slug=tenant.slug) + path


def admin_overview(tenant: Tenant) -> dict:
    """The admin dashboard: what needs attention, and use of each plan limit.

    Counts come from each module's own selectors (module boundary rule).
    """
    from accounts.selectors import admin_seats_used, customer_counts, open_invitations
    from catalog.selectors import live_product_count, product_counts
    from pricing.selectors import live_price_list_count

    cafes = customer_counts(tenant)
    used = {
        "customers": cafes["approved"],
        "products": live_product_count(tenant),
        "price_lists": live_price_list_count(tenant),
        "admin_users": admin_seats_used(tenant),
    }
    return {
        "plan": {"code": tenant.plan.code, "name": tenant.plan.name},
        "usage": {
            key: {"used": count, "limit": tenant.plan.limits.get(key)}
            for key, count in used.items()
        },
        "attention": {
            "pending_customers": cafes["pending"],
            "open_invitations": open_invitations(tenant).count(),
        },
        "customers": cafes,
        "products": product_counts(tenant),
    }
