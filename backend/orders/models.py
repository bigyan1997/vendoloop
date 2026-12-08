"""Orders: what a customer has asked to be delivered on one date.

A customer can place several orders for the same delivery date. They're linked by
(customer, delivery_date): one delivery, one minimum order check, and (later) one stop on
the run and one block on the production list.

Prices are copied onto each line when it's priced, so later price changes don't touch it.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from accounts.models import Customer
from catalog.models import Variant
from common.models import TenantModel
from common.time import sydney_now

MAX_QUANTITY = 9999


def _money(**kwargs):
    return models.DecimalField(max_digits=12, decimal_places=2, **kwargs)


class Order(TenantModel):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        LOCKED = "locked", "Locked"  # set by the lock job (with standing orders); see shown_status
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    number = models.PositiveIntegerField(help_text="Order number, from 1001 for each wholesaler.")
    customer = models.ForeignKey(Customer, on_delete=models.PROTECT, related_name="orders")
    delivery_date = models.DateField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SUBMITTED)
    reference = models.CharField(
        max_length=50, blank=True, help_text="The customer's own reference, e.g. a PO number."
    )
    note = models.CharField(max_length=500, blank=True, help_text="From the customer.")

    # Who placed it. A staff member using "view as customer" is recorded as themselves.
    placed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    placed_by_name = models.CharField(max_length=150)
    placed_by_staff = models.BooleanField(default=False)

    subtotal = _money(default=0)  # ex GST
    gst = _money(default=0)
    total = _money(default=0)
    payment_terms_days = models.PositiveSmallIntegerField(
        help_text="Copied from the customer/wholesaler when placed."
    )
    # The latest cutoff among its lines: after this the customer can't change anything.
    locks_at = models.DateTimeField()

    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancelled_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    cancel_reason = models.CharField(max_length=300, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    delivered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    # Made from a standing order ("regular order") by the nightly job. `scheduled_for` is the
    # regular day it was made for; delivery_date can differ when a holiday moves it.
    standing_order = models.ForeignKey(
        "standing.StandingOrder",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="orders",
    )
    scheduled_for = models.DateField(null=True, blank=True)
    below_minimum = models.BooleanField(
        default=False,
        help_text="A generated order under the minimum: made anyway, flagged to the office.",
    )

    class Meta:
        ordering = ["-delivery_date", "-number"]
        constraints = [
            models.UniqueConstraint(fields=["tenant", "number"], name="order_number_unique"),
            # The nightly job can run twice without making doubles.
            models.UniqueConstraint(
                fields=["standing_order", "scheduled_for"],
                condition=Q(standing_order__isnull=False) & ~Q(status="cancelled"),
                name="order_one_per_standing_day",
            ),
        ]
        indexes = [
            models.Index(fields=["tenant", "delivery_date"]),
            models.Index(fields=["tenant", "customer", "delivery_date"]),
            models.Index(fields=["tenant", "status"]),
        ]

    def __str__(self) -> str:
        return f"#{self.number}"

    @property
    def is_open(self) -> bool:
        """Still being prepared: can be changed (within the cutoff rules) or cancelled."""
        return self.status in (self.Status.SUBMITTED, self.Status.LOCKED)

    @property
    def earliest_lock(self):
        """The first cutoff among its live lines: after it, the order can't be skipped."""
        locks = [line.lock_at for line in self.lines.all() if line.removed_at is None]
        return min(locks) if locks else self.locks_at

    @property
    def shown_status(self) -> str:
        """Submitted turns into Locked once every line's cutoff has passed, even before the
        lock job has run."""
        if self.status == self.Status.SUBMITTED and sydney_now() >= self.locks_at:
            return self.Status.LOCKED
        return self.status


class OrderLine(TenantModel):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="lines")
    variant = models.ForeignKey(Variant, on_delete=models.PROTECT, related_name="+")
    # Copies, so the order reads the same if the product is renamed or archived later.
    sku = models.CharField(max_length=64)
    product_name = models.CharField(max_length=150)
    variant_name = models.CharField(max_length=100)
    unit = models.CharField(max_length=20)
    pack_size = models.DecimalField(max_digits=10, decimal_places=3)
    # The customer's choices, e.g. {"Cut": "Thin 14mm"} (catalog/options.py). A copy.
    options = models.JSONField(default=dict, blank=True)
    quantity = models.PositiveIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(MAX_QUANTITY)]
    )
    unit_price = _money(help_text="Ex GST, copied when priced.")
    gst_applicable = models.BooleanField()
    line_total = _money(help_text="quantity x unit price, ex GST.")
    line_gst = _money()
    lock_at = models.DateTimeField(help_text="This line's cutoff for the delivery date.")
    # Office changes after the cutoff are flagged for the production list and the admin.
    changed_after_cutoff = models.BooleanField(default=False)
    removed_at = models.DateTimeField(null=True, blank=True)
    removed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    late_removal = models.BooleanField(default=False, help_text="Removed after its cutoff.")

    class Meta:
        ordering = ["product_name", "variant_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "variant", "options"],
                condition=Q(removed_at__isnull=True),
                name="order_line_one_per_variant_options",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.quantity} x {self.sku}"
