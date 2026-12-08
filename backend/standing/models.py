"""Standing orders ("Regular orders" on screen): a customer's weekly order, set up once.

A StandingOrder is a TEMPLATE: a weekday and its lines. Every night the generation job
(standing/services.py) turns it into real orders.Order rows for the next 14 days. Those are
ordinary orders: cutoffs, prices, GST and editing all work as for any order.

- Edit "just this week": change the generated Order (orders services, as usual).
- Edit "every week": change the template; generated orders not yet locked follow it.
- Pause: no new orders; upcoming ones not yet locked are cancelled. Nothing is deleted.
- Skip one week: the customer cancels that week's order; a StandingOrderSkip stops the
  nightly job making it again.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from accounts.models import Customer
from catalog.models import Variant
from common.models import TenantModel

MAX_QUANTITY = 9999
MAX_LINES = 100


class StandingOrder(TenantModel):
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="standing_orders")
    weekday = models.PositiveSmallIntegerField(
        validators=[MaxValueValidator(6)], help_text="0 = Monday ... 6 = Sunday."
    )
    reference = models.CharField(max_length=50, blank=True, help_text="Copied onto each order.")
    note = models.CharField(max_length=500, blank=True, help_text="Copied onto each order.")
    paused_at = models.DateTimeField(null=True, blank=True)
    paused_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["weekday"]
        constraints = [
            # One regular order per weekday per customer: "your Tuesday order".
            models.UniqueConstraint(
                fields=["customer", "weekday"], name="standing_one_per_customer_weekday"
            ),
            models.CheckConstraint(
                condition=models.Q(weekday__lte=6), name="standing_weekday_range"
            ),
        ]
        indexes = [models.Index(fields=["tenant", "paused_at"])]

    def __str__(self) -> str:
        return f"{self.customer} every weekday {self.weekday}"

    @property
    def is_active(self) -> bool:
        return self.paused_at is None


class StandingOrderLine(TenantModel):
    standing_order = models.ForeignKey(
        StandingOrder, on_delete=models.CASCADE, related_name="lines"
    )
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="+")
    options = models.JSONField(default=dict, blank=True, help_text='e.g. {"Cut": "Thin"}.')
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(MAX_QUANTITY)]
    )

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["standing_order", "variant", "options"],
                name="standing_line_one_per_variant_options",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantity} x {self.variant_id}"


class StandingOrderSkip(TenantModel):
    """One week the customer (or office) skipped. The date is the regular day it was for."""

    standing_order = models.ForeignKey(
        StandingOrder, on_delete=models.CASCADE, related_name="skips"
    )
    scheduled_for = models.DateField()
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["standing_order", "scheduled_for"], name="standing_skip_once"
            ),
        ]
