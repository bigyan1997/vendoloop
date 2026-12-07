from datetime import time

from django.core.validators import MaxValueValidator
from django.db import models

from common.richtext import empty_doc
from common.validators import validate_abn, validate_au_phone

from .validators import (
    validate_delivery_areas,
    validate_hex_color,
    validate_landing_about,
    validate_tenant_slug,
)

# A cutoff further out than two weeks is almost certainly a typo.
MAX_CUTOFF_DAYS = 14


class Plan(models.Model):
    """A subscription plan. What it allows lives in two JSON fields.

    limits:   {"customers": 150, "products": 2000, ...}  null means unlimited.
    features: {"xero": true, "custom_domain": false, ...}

    Read them only through tenants/entitlements.py.
    """

    code = models.SlugField(unique=True)
    name = models.CharField(max_length=50)
    limits = models.JSONField(default=dict, blank=True)
    features = models.JSONField(default=dict, blank=True)

    def __str__(self) -> str:
        return self.name


def logo_path(tenant: "Tenant", filename: str) -> str:
    return f"tenants/{tenant.pk}/logo/{filename}"


def cover_path(tenant: "Tenant", filename: str) -> str:
    return f"tenants/{tenant.pk}/cover/{filename}"


class Tenant(models.Model):
    """A wholesaler using Vendoloop. Its slug is its subdomain: {slug}.vendoloop.com.au."""

    name = models.CharField(max_length=120)
    slug = models.SlugField(max_length=63, unique=True, validators=[validate_tenant_slug])
    abn = models.CharField(
        "ABN", max_length=11, blank=True, validators=[validate_abn], help_text="11 digits."
    )
    brand_color = models.CharField(
        max_length=7,
        blank=True,
        validators=[validate_hex_color],
        help_text="Overrides the primary colour in this wholesaler's portal, e.g. #2F6B3A.",
    )
    logo_url = models.URLField(
        blank=True, help_text="An outside logo address. An uploaded logo wins."
    )
    # Uploaded through tenants.services.set_image only: always a clean, re-saved WebP.
    logo = models.ImageField(upload_to=logo_path, blank=True, max_length=200)
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="tenants")
    is_active = models.BooleanField(
        default=True, help_text="Inactive wholesalers' sites return 404. Data is never deleted."
    )
    # The last fallback for cutoffs: variant -> category -> these. "1 day before at 2 pm".
    default_cutoff_days_before = models.PositiveSmallIntegerField(
        default=1,
        validators=[MaxValueValidator(MAX_CUTOFF_DAYS)],
        help_text="Days before delivery that orders lock (0 = same day).",
    )
    default_cutoff_time = models.TimeField(
        default=time(14, 0), help_text="Sydney time on that day, e.g. 14:00."
    )

    # The public landing page (the front page of their site for people not signed in).
    # All optional: blank fields fall back to sensible text, or the section is hidden.
    landing_eyebrow = models.CharField(
        max_length=80,
        blank=True,
        help_text='Small line above the headline, e.g. "Bakery supply · Sydney".',
    )
    landing_headline = models.CharField(
        max_length=100, blank=True, help_text="The big headline. Its last word is highlighted."
    )
    landing_intro = models.CharField(max_length=400, blank=True)
    # Formatted text (bold, lists, links) as rich-text JSON. Empty = the section is hidden.
    landing_about = models.JSONField(default=empty_doc, validators=[validate_landing_about])
    # TODO(phase2): replace with real delivery zones.
    landing_delivery_areas = models.JSONField(
        default=list, blank=True, validators=[validate_delivery_areas]
    )
    landing_phone = models.CharField(max_length=20, blank=True, validators=[validate_au_phone])
    landing_email = models.EmailField(blank=True)
    landing_cover = models.ImageField(upload_to=cover_path, blank=True, max_length=200)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # TODO(phase3): Domain model for verified custom domains (orders.theirsite.com.au).

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
