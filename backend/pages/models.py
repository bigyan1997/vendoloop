"""A wholesaler's own pages on their site (About us, Delivery info, FAQs...), written in a
rich-text editor and stored as checked JSON (see content.py)."""

from django.core.validators import RegexValidator
from django.db import models
from django.db.models import Q

from common.models import TenantModel

from .content import SLUG_PATTERN, empty_doc, validate_content


class Page(TenantModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"

    title = models.CharField(max_length=80)
    slug = models.CharField(
        max_length=60,
        validators=[
            RegexValidator(
                SLUG_PATTERN, "Use lowercase letters, numbers and single hyphens, e.g. about-us."
            )
        ],
        help_text="Its address: /pages/<slug>.",
    )
    content = models.JSONField(default=empty_doc, validators=[validate_content])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    in_header = models.BooleanField(default=True, help_text="Shown in the top menu.")
    in_footer = models.BooleanField(default=False, help_text="Linked at the bottom of every page.")
    position = models.PositiveIntegerField(default=0, help_text="Menu order, lowest first.")

    class Meta:
        ordering = ["position", "id"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "slug"], name="page_slug_unique_per_tenant"),
        ]
        indexes = [
            models.Index(
                fields=["tenant", "status"], condition=Q(status="published"), name="page_published"
            )
        ]

    def __str__(self) -> str:
        return self.title


def page_image_path(image: "PageImage", filename: str) -> str:
    return f"tenants/{image.tenant_id}/pages/{filename}"


class PageImage(TenantModel):
    """A photo uploaded for one page (always a clean WebP: common/images.py).
    Deleted with its page, and when a save leaves it unused."""

    page = models.ForeignKey(Page, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to=page_image_path, max_length=200)
