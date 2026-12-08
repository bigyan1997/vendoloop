"""Reads. Other apps may call these."""

from datetime import date

from .models import Tenant, TenantHoliday


def get_active_tenant_by_slug(slug: str) -> Tenant | None:
    return Tenant.objects.select_related("plan").filter(slug=slug, is_active=True).first()


def tenant_config(tenant: Tenant) -> dict:
    """What the frontend needs on load: branding and which features to show or lock."""
    return {
        "name": tenant.name,
        "slug": tenant.slug,
        "logo_url": logo_url(tenant),
        "brand_color": tenant.brand_color or None,
        "plan": {"code": tenant.plan.code, "name": tenant.plan.name},
        "features": tenant.plan.features,
        # Public by design: it's what the landing page shows to anyone.
        "default_cutoff": {
            "days_before": tenant.default_cutoff_days_before,
            "time": tenant.default_cutoff_time.strftime("%H:%M"),
        },
        "delivery_weekdays": tenant.delivery_weekdays,
        # Published pages for the site's menu and footer (pages module).
        "menu": _menu(tenant),
        "landing": {
            "eyebrow": tenant.landing_eyebrow,
            "headline": tenant.landing_headline,
            "intro": tenant.landing_intro,
            "about": tenant.landing_about,
            "delivery_areas": tenant.landing_delivery_areas,
            "phone": tenant.landing_phone,
            "email": tenant.landing_email,
            "cover_url": tenant.landing_cover.url if tenant.landing_cover else None,
        },
    }


def _menu(tenant: Tenant) -> list[dict]:
    from pages.selectors import menu

    return menu(tenant)


def logo_url(tenant: Tenant) -> str | None:
    """The uploaded logo, else an outside logo address, else None (initials are shown)."""
    if tenant.logo:
        return tenant.logo.url
    return tenant.logo_url or None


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
    from pages.selectors import page_count
    from pricing.selectors import live_price_list_count

    cafes = customer_counts(tenant)
    used = {
        "customers": cafes["approved"],
        "products": live_product_count(tenant),
        "price_lists": live_price_list_count(tenant),
        "admin_users": admin_seats_used(tenant),
        "pages": page_count(tenant),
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


def holiday_dates(tenant: Tenant, start: date, end: date) -> set[date]:
    """The wholesaler's holidays from start to end (both included): no deliveries."""
    return set(
        TenantHoliday.objects.for_tenant(tenant)
        .filter(date__gte=start, date__lte=end)
        .values_list("date", flat=True)
    )


def holidays_for_admin(tenant: Tenant):
    return TenantHoliday.objects.for_tenant(tenant)


def active_tenants():
    """Every live wholesaler: for jobs that run across all of them (one at a time)."""
    return Tenant.objects.filter(is_active=True).order_by("pk")
