"""Reads. Other apps may call these."""

from django.db.models import QuerySet

from tenants.models import Tenant

from .models import Page, PageImage


def pages_for_admin(tenant: Tenant) -> QuerySet[Page]:
    return Page.objects.for_tenant(tenant).prefetch_related("images")


def page_count(tenant: Tenant) -> int:
    """What the plan's "pages" limit counts: every page, draft or published."""
    return Page.objects.for_tenant(tenant).count()


def published_page(tenant: Tenant, slug: str) -> Page | None:
    return (
        Page.objects.for_tenant(tenant)
        .filter(slug=slug, status=Page.Status.PUBLISHED)
        .prefetch_related("images")
        .first()
    )


def menu(tenant: Tenant) -> list[dict]:
    """Published pages for the site's top menu and footer, in the wholesaler's order."""
    rows = Page.objects.for_tenant(tenant).filter(status=Page.Status.PUBLISHED)
    return [
        {"title": p.title, "slug": p.slug, "in_header": p.in_header, "in_footer": p.in_footer}
        for p in rows
        if p.in_header or p.in_footer
    ]


def image_urls(page: Page) -> dict[int, str]:
    """{PageImage id: url} for one page (uses the prefetched images when there are some)."""
    return {img.pk: img.image.url for img in page.images.all()}


def images_of(page: Page) -> QuerySet[PageImage]:
    return PageImage.objects.for_tenant(page.tenant).filter(page=page)
