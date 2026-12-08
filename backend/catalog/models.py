"""What a wholesaler sells: suppliers, categories, products and their variants.

A café orders a *variant* ("Sourdough loaf, 800g single"), never a product. Each variant has
its own SKU, price and GST flag. Nothing here is ever deleted: products and variants are
archived, because orders will keep pointing at them.
"""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from common.models import TenantModel
from common.richtext import empty_doc
from common.validators import validate_au_phone
from tenants.models import MAX_CUTOFF_DAYS

from .options import validate_definition as validate_options
from .validators import validate_description, validate_image_url

validate_sku = RegexValidator(
    r"^[A-Za-z0-9][A-Za-z0-9._/-]*$",
    "Use letters, numbers, dots, dashes, underscores or slashes (no spaces), e.g. BRD-SD-800.",
)

# Categories nest up to three levels, e.g. Breads > Loaves > Sourdough (agreed 08/12/2026).
MAX_CATEGORY_DEPTH = 3
# "/" joins a category path in imports ("Breads/Loaves") and ";" separates several paths.
validate_category_name = RegexValidator(
    r"^[^/;]+$", "A category name can't contain / or ; (they separate categories in imports)."
)

# Both cutoff fields are set together, or neither (then the next fallback applies).
CUTOFF_PAIR = Q(cutoff_days_before__isnull=True, cutoff_time__isnull=True) | Q(
    cutoff_days_before__isnull=False, cutoff_time__isnull=False
)


class CutoffFields(models.Model):
    cutoff_days_before = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(MAX_CUTOFF_DAYS)],
        help_text="Days before delivery that orders lock. Empty = use the next fallback.",
    )
    cutoff_time = models.TimeField(null=True, blank=True, help_text="Sydney time, e.g. 14:00.")

    class Meta:
        abstract = True


class Supplier(TenantModel):
    """Who makes or supplies a product. Production lists (phase 2) are sent to them."""

    name = models.CharField(max_length=120)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=20, blank=True, validators=[validate_au_phone])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint("tenant", Lower("name"), name="supplier_name_unique"),
        ]

    def __str__(self) -> str:
        return self.name


class Category(TenantModel, CutoffFields):
    """E.g. Breads, or Breads > Loaves > Sourdough (up to MAX_CATEGORY_DEPTH levels). Can set
    a default cutoff for its products; subcategories without one use their parent's."""

    name = models.CharField(max_length=80, validators=[validate_category_name])
    parent = models.ForeignKey(
        "self", on_delete=models.PROTECT, null=True, blank=True, related_name="children"
    )
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive categories hide their products, and their subcategories, from cafés.",
    )

    class Meta:
        verbose_name_plural = "categories"
        ordering = ["sort_order", "name"]
        constraints = [
            # Unique among its siblings: "Quiches" can sit under two different parents.
            models.UniqueConstraint(
                "tenant",
                "parent",
                Lower("name"),
                name="category_name_unique",
                nulls_distinct=False,
            ),
            models.CheckConstraint(condition=CUTOFF_PAIR, name="category_cutoff_pair"),
        ]

    def __str__(self) -> str:
        return self.name

    def ancestors(self) -> list["Category"]:
        """Parent first, then its parent. Select parent__parent to avoid extra queries."""
        found, node = [], self.parent
        while node is not None and len(found) < MAX_CATEGORY_DEPTH:
            found.append(node)
            node = node.parent
        return found

    @property
    def path(self) -> str:
        """ "Breads / Loaves / Sourdough": how admin screens and imports name it."""
        return " / ".join([c.name for c in reversed(self.ancestors())] + [self.name])


class PrivacyGroup(TenantModel):
    """Restricts who can see some products. A product with no privacy groups is visible to
    every approved café; a product in one or more groups is visible only to cafés in at least
    one of them. A café can be in several groups."""

    name = models.CharField(max_length=80)
    customers = models.ManyToManyField(
        "accounts.Customer", blank=True, related_name="privacy_groups"
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint("tenant", Lower("name"), name="privacy_group_name_unique"),
        ]

    def __str__(self) -> str:
        return self.name


def product_image_path(product: "Product", filename: str) -> str:
    return f"tenants/{product.tenant_id}/products/{filename}"


class Product(TenantModel):
    name = models.CharField(max_length=150)
    # Formatted (bold, lists, links) as rich-text JSON. Change both through
    # catalog.services.description_fields() so they stay in step.
    description_rich = models.JSONField(default=empty_doc, validators=[validate_description])
    # The same words as plain text: for search, CSV export/import and short previews.
    description = models.TextField(max_length=3000, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    # Where else it shows, e.g. also under Dietary > Gluten Free. Cutoffs and the admin list use
    # the main category only.
    extra_categories = models.ManyToManyField(Category, blank=True, related_name="extra_products")
    supplier = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, null=True, blank=True, related_name="products"
    )
    image_url = models.URLField(
        blank=True,
        validators=[validate_image_url],
        help_text="An outside photo address. An uploaded photo wins.",
    )
    # Uploaded through catalog.services.set_product_image only: always a clean, re-saved WebP.
    image = models.ImageField(upload_to=product_image_path, blank=True, max_length=200)
    is_active = models.BooleanField(
        default=True, help_text="Off = hidden from cafés for now (e.g. out of season)."
    )
    archived_at = models.DateTimeField(
        null=True, blank=True, help_text="Archived = removed. Doesn't count toward the plan."
    )
    # Choices the customer makes when ordering (catalog/options.py), e.g.
    # [{"name": "Cut", "choices": ["Uncut", "Thin 14mm"]}]. Same price whatever is chosen.
    options = models.JSONField(default=list, blank=True, validators=[validate_options])
    privacy_groups = models.ManyToManyField(
        PrivacyGroup,
        blank=True,
        related_name="products",
        help_text="Empty = every café. Otherwise only cafés in one of these groups see it.",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            # Names identify products in CSV imports, so two live products can't share one.
            models.UniqueConstraint(
                "tenant",
                Lower("name"),
                condition=Q(archived_at__isnull=True),
                name="product_name_unique_live",
            ),
        ]

    def __str__(self) -> str:
        return self.name

    @property
    def photo_url(self) -> str | None:
        """The uploaded photo, else the outside address, else None."""
        if self.image:
            return self.image.url
        return self.image_url or None


class Unit(models.TextChoices):
    EACH = "each", "Each"
    KG = "kg", "Kilogram"
    G = "g", "Gram"
    L = "l", "Litre"
    ML = "ml", "Millilitre"
    PACK = "pack", "Pack"
    CASE = "case", "Case"
    BOX = "box", "Box"
    TRAY = "tray", "Tray"
    BAG = "bag", "Bag"
    DOZEN = "dozen", "Dozen"


class Variant(TenantModel, CutoffFields):
    """What a café actually orders. Prices are ex GST; GST is added by common.money.add_gst."""

    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="variants")
    sku = models.CharField("SKU", max_length=64, validators=[validate_sku])
    name = models.CharField(max_length=100, help_text='e.g. "800g single" or "Case of 6".')
    unit = models.CharField(max_length=10, choices=Unit.choices)
    pack_size = models.DecimalField(
        max_digits=10,
        decimal_places=3,
        default=1,
        validators=[MinValueValidator(Decimal("0.001"))],
        help_text="How many units in one, e.g. 6 for a case of 6, 2.5 for a 2.5 kg bag.",
    )
    base_price = models.DecimalField(
        "Base price (ex GST)",
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    # No default on purpose: a wrong guess means wrong tax on every invoice.
    gst_applicable = models.BooleanField("GST applies")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["sort_order", "name"]
        constraints = [
            # Unique even when archived: an old order's SKU must always mean one thing.
            models.UniqueConstraint("tenant", Lower("sku"), name="variant_sku_unique"),
            models.CheckConstraint(
                condition=Q(base_price__gte=0), name="variant_price_not_negative"
            ),
            models.CheckConstraint(condition=Q(pack_size__gt=0), name="variant_pack_size_positive"),
            models.CheckConstraint(condition=CUTOFF_PAIR, name="variant_cutoff_pair"),
        ]

    def __str__(self) -> str:
        return f"{self.product.name}: {self.name} ({self.sku})"
