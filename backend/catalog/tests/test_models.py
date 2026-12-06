"""Database-level rules: they hold even if a bug skips the service layer."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from catalog.models import Variant
from catalog.tests.factories import CategoryFactory, ProductFactory, VariantFactory
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db


def test_sku_is_unique_per_wholesaler_ignoring_case():
    variant = VariantFactory(sku="BRD-1")
    with pytest.raises(IntegrityError):
        VariantFactory(product__category__tenant=variant.tenant, sku="brd-1")


def test_two_wholesalers_can_use_the_same_sku():
    VariantFactory(sku="BRD-1")
    VariantFactory(sku="BRD-1")  # a different wholesaler (new tenant)
    assert Variant.objects.filter(sku="BRD-1").count() == 2


def test_gst_flag_has_no_default():
    product = ProductFactory()
    with pytest.raises(IntegrityError):
        Variant.objects.create(
            tenant=product.tenant,
            product=product,
            sku="X",
            name="x",
            unit="each",
            base_price=Decimal("1.00"),
            gst_applicable=None,
        )


def test_price_cant_be_negative():
    with pytest.raises(IntegrityError):
        VariantFactory(base_price=Decimal("-0.01"))


def test_cutoff_needs_both_fields():
    with pytest.raises(IntegrityError):
        CategoryFactory(cutoff_days_before=1, cutoff_time=None)


def test_live_product_names_are_unique_but_archived_ones_dont_block():
    tenant = TenantFactory()
    old = ProductFactory(category__tenant=tenant, name="Sourdough")
    with pytest.raises(IntegrityError):
        with transaction.atomic():
            ProductFactory(category__tenant=tenant, name="SOURDOUGH")
    old.archived_at = timezone.now()
    old.save()
    ProductFactory(category__tenant=tenant, name="Sourdough")
