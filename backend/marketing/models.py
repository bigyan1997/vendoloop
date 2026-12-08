"""Vendoloop's own website (the root domain): wholesalers asking to join.

Not a tenant model: these are Vendoloop's prospects, not any wholesaler's data. Only
platform staff see them (Django admin).
"""

from django.db import models


class WaitlistEntry(models.Model):
    class Sells(models.TextChoices):
        BAKERY = "bakery", "Bakery"
        COFFEE = "coffee", "Coffee"
        PRODUCE = "produce", "Fruit and vegetables"
        MEAT_SEAFOOD = "meat_seafood", "Meat and seafood"
        DAIRY = "dairy", "Dairy and chilled"
        BEVERAGES = "beverages", "Beverages"
        DRY_GOODS = "dry_goods", "Dry goods and grocery"
        OTHER = "other", "Something else"

    class Customers(models.TextChoices):
        UNDER_30 = "under_30", "Up to 30"
        FROM_30_TO_150 = "30_150", "30 to 150"
        OVER_150 = "over_150", "More than 150"
        NOT_SURE = "not_sure", "Not sure"

    class Plan(models.TextChoices):
        STARTER = "starter", "Starter"
        GROWTH = "growth", "Growth"
        PRO = "pro", "Pro"
        NOT_SURE = "not_sure", "Not sure yet"

    class Status(models.TextChoices):
        NEW = "new", "New"
        CONTACTED = "contacted", "Contacted"
        SET_UP = "set_up", "Account set up"
        NOT_A_FIT = "not_a_fit", "Not a fit"

    business_name = models.CharField(max_length=150)
    contact_name = models.CharField(max_length=150)
    # One entry per email (stored lower case): asking again updates it.
    email = models.EmailField(max_length=254, unique=True)
    phone = models.CharField(max_length=20, blank=True)
    sells = models.CharField(max_length=20, choices=Sells.choices)
    customers = models.CharField(max_length=20, choices=Customers.choices)
    plan = models.CharField(max_length=20, choices=Plan.choices, default=Plan.NOT_SURE)
    wants_demo = models.BooleanField(default=False)
    message = models.TextField(max_length=1000, blank=True)

    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    # The wholesaler this entry became ("Set up account" in the Django admin).
    tenant = models.OneToOneField(
        "tenants.Tenant",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="waitlist_entry",
    )
    staff_notes = models.TextField(blank=True)
    times_submitted = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "waitlist entry"
        verbose_name_plural = "waitlist"

    def __str__(self):
        return f"{self.business_name} ({self.email})"
