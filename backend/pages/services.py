"""Writes. Every change is owner-only (checked in views), audited, and limited by the plan."""

from django.core.files.storage import default_storage
from django.db import IntegrityError, transaction

from accounts import audit
from common.errors import DomainError
from common.images import clean_image
from tenants.entitlements import require_within_limit
from tenants.models import Tenant

from .content import image_ids
from .models import Page, PageImage
from .selectors import images_of, page_count

PAGE_IMAGE = {"max_bytes": 5 * 1024 * 1024, "max_side": 1600}
MAX_IMAGES_PER_PAGE = 30


class SlugTaken(DomainError):
    code = "slug_taken"
    default_message = "Another page already uses this address. Choose a different one."


class UnknownImage(DomainError):
    code = "unknown_image"
    default_message = "A photo block points at a photo that isn't uploaded to this page."


class TooManyImages(DomainError):
    code = "too_many_images"
    default_message = f"Up to {MAX_IMAGES_PER_PAGE} photos on a page."


class BadOrder(DomainError):
    code = "bad_order"
    default_message = "Send every page exactly once."


def _lock_tenant(tenant: Tenant) -> Tenant:
    """Lock the wholesaler's row so two requests at once can't both squeeze under the limit."""
    return Tenant.objects.select_for_update().get(pk=tenant.pk)


def _slug_free(tenant: Tenant, slug: str, exclude: Page | None = None) -> None:
    taken = Page.objects.for_tenant(tenant).filter(slug=slug)
    if exclude is not None:
        taken = taken.exclude(pk=exclude.pk)
    if taken.exists():
        raise SlugTaken()


def _delete_files_later(names: list[str]) -> None:
    for name in names:
        transaction.on_commit(lambda name=name: default_storage.delete(name))


@transaction.atomic
def create_page(request, tenant: Tenant, data: dict) -> Page:
    tenant = _lock_tenant(tenant)
    require_within_limit(tenant, "pages", page_count(tenant) + 1)
    _slug_free(tenant, data["slug"])
    if "content" in data and image_ids(data["content"]):
        raise UnknownImage()  # a new page has no photos yet
    last = Page.objects.for_tenant(tenant).order_by("-position").first()
    try:
        with transaction.atomic():
            page = Page.objects.create(
                tenant=tenant, position=(last.position + 1) if last else 0, **data
            )
    except IntegrityError as error:  # two saves at once with the same address
        raise SlugTaken() from error
    audit.record(
        "pages.page.created", tenant=tenant, actor=request.user, target=page, request=request
    )
    return page


@transaction.atomic
def update_page(request, page: Page, data: dict) -> Page:
    if "slug" in data:
        _slug_free(page.tenant, data["slug"], exclude=page)
    unused = []
    if "content" in data:
        used = image_ids(data["content"])
        mine = {img.pk: img for img in images_of(page)}
        if not used <= set(mine):
            raise UnknownImage()
        unused = [img for pk, img in mine.items() if pk not in used]
    changed = [k for k, v in data.items() if getattr(page, k) != v]
    for key in changed:
        setattr(page, key, data[key])
    if changed:
        page.full_clean()
        try:
            with transaction.atomic():
                page.save(update_fields=[*changed, "updated_at"])
        except IntegrityError as error:
            raise SlugTaken() from error
        audit.record(
            "pages.page.updated",
            tenant=page.tenant,
            actor=request.user,
            target=page,
            request=request,
            fields=changed,
        )
    # Photos uploaded to this page but no longer in any block: tidy them away.
    _delete_files_later([img.image.name for img in unused])
    PageImage.objects.filter(pk__in=[img.pk for img in unused]).delete()
    return page


@transaction.atomic
def delete_page(request, page: Page) -> None:
    names = [img.image.name for img in images_of(page)]
    audit.record(
        "pages.page.deleted",
        tenant=page.tenant,
        actor=request.user,
        target=page,
        request=request,
        title=page.title,
    )
    page.delete()  # its PageImage rows go with it (CASCADE)
    _delete_files_later(names)


@transaction.atomic
def add_image(request, page: Page, upload) -> PageImage:
    """Store a clean copy of an uploaded photo for this page. Put it in an image block next.
    Raises django ValidationError if it isn't an acceptable image."""
    if images_of(page).count() >= MAX_IMAGES_PER_PAGE:
        raise TooManyImages()
    content = clean_image(upload, **PAGE_IMAGE)
    image = PageImage(tenant=page.tenant, page=page)
    image.image.save(content.name, content, save=False)
    image.save()
    audit.record(
        "pages.image.uploaded", tenant=page.tenant, actor=request.user, target=page, request=request
    )
    return image


@transaction.atomic
def reorder_pages(request, tenant: Tenant, ids: list[int]) -> None:
    pages = {p.pk: p for p in Page.objects.for_tenant(tenant).select_for_update()}
    if sorted(ids) != sorted(pages) or len(ids) != len(set(ids)):
        raise BadOrder()
    for position, pk in enumerate(ids):
        if pages[pk].position != position:
            pages[pk].position = position
            pages[pk].save(update_fields=["position", "updated_at"])
    audit.record(
        "pages.reordered", tenant=tenant, actor=request.user, target=tenant, request=request
    )
