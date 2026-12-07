"""What each café pays. Prices are ex GST, like Variant.base_price.

A café's price for a variant is worked out by pricing.selectors.get_price(), first match wins:
1. a CustomerPriceOverride (a price set for this one café)
2. its PriceList, using the biggest quantity break the order reaches
3. its CustomerGroup discount (%) off the base price
4. Variant.base_price
"""

from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from common.models import TenantModel

MONEY = {"max_digits": 12, "decimal_places": 2, "validators": [MinValueValidator(Decimal("0"))]}


class PriceList(TenantModel):
    """A named set of prices, e.g. "Wholesale A". Many cafés can share one.

    Archived, never deleted: the audit log and (later) orders refer to it. Archived lists
    don't count toward the plan's "price_lists" limit, and cafés on one fall back to their
    group discount, then the base price.
    """

    name = models.CharField(max_length=80)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                "tenant",
                Lower("name"),
                condition=Q(archived_at__isnull=True),
                name="price_list_name_unique_live",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class PriceListItem(TenantModel):
    """One price for one variant on one list, from `min_qty` up.

    Quantity breaks are several rows: 1+ at $4.50 and 10+ at $4.10. With only a 10+ row,
    an order of 3 doesn't use the list at all (it falls through to the group or base price).
    """

    price_list = models.ForeignKey(PriceList, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(
        "catalog.Variant", on_delete=models.PROTECT, related_name="price_list_items"
    )
    min_qty = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.DecimalField("Price (ex GST)", **MONEY)

    class Meta:
        ordering = ["variant_id", "min_qty"]
        constraints = [
            models.UniqueConstraint(
                fields=["price_list", "variant", "min_qty"], name="price_list_item_unique_break"
            ),
            models.CheckConstraint(condition=Q(min_qty__gte=1), name="price_list_item_min_qty"),
            models.CheckConstraint(condition=Q(price__gte=0), name="price_list_item_price"),
        ]
        indexes = [models.Index(fields=["price_list", "variant"])]

    def __str__(self) -> str:
        return f"{self.price_list}: {self.variant_id} {self.min_qty}+ @ {self.price}"


class CustomerGroup(TenantModel):
    """Cafés that get the same % off the base price, e.g. "Hotels, 8%"."""

    name = models.CharField(max_length=80)
    discount_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
        help_text="e.g. 8.5 for 8.5% off the base price.",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint("tenant", Lower("name"), name="customer_group_name_unique"),
            models.CheckConstraint(
                condition=Q(discount_percent__gte=0, discount_percent__lte=100),
                name="customer_group_discount_range",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class CustomerPricing(TenantModel):
    """Which price list and group a café is on. Kept here, not on accounts.Customer, so the
    pricing module owns everything about prices. No row = no list and no group."""

    customer = models.OneToOneField(
        "accounts.Customer", on_delete=models.CASCADE, related_name="pricing"
    )
    price_list = models.ForeignKey(
        PriceList, on_delete=models.PROTECT, null=True, blank=True, related_name="assignments"
    )
    group = models.ForeignKey(
        CustomerGroup, on_delete=models.PROTECT, null=True, blank=True, related_name="assignments"
    )

    class Meta:
        verbose_name_plural = "customer pricing"

    def __str__(self) -> str:
        return f"{self.customer}: {self.price_list or '-'} / {self.group or '-'}"


class CustomerPriceOverride(TenantModel):
    """A flat price for one café and one variant. Beats everything else, no quantity breaks."""

    customer = models.ForeignKey(
        "accounts.Customer", on_delete=models.CASCADE, related_name="price_overrides"
    )
    variant = models.ForeignKey(
        "catalog.Variant", on_delete=models.PROTECT, related_name="price_overrides"
    )
    price = models.DecimalField("Price (ex GST)", **MONEY)

    class Meta:
        ordering = ["customer_id", "variant_id"]
        constraints = [
            models.UniqueConstraint(fields=["customer", "variant"], name="price_override_unique"),
            models.CheckConstraint(condition=Q(price__gte=0), name="price_override_price"),
        ]

    def __str__(self) -> str:
        return f"{self.customer}: {self.variant_id} @ {self.price}"
