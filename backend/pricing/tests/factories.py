from decimal import Decimal

import factory

from accounts.tests.factories import CustomerFactory
from catalog.tests.factories import VariantFactory
from pricing.models import (
    CustomerGroup,
    CustomerPriceOverride,
    CustomerPricing,
    PriceList,
    PriceListItem,
)
from tenants.tests.factories import TenantFactory


class PriceListFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PriceList

    tenant = factory.SubFactory(TenantFactory)
    name = factory.Sequence(lambda n: f"Wholesale {n}")


class PriceListItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = PriceListItem

    price_list = factory.SubFactory(PriceListFactory)
    tenant = factory.SelfAttribute("price_list.tenant")
    variant = factory.SubFactory(
        VariantFactory, product__category__tenant=factory.SelfAttribute("....tenant")
    )
    min_qty = 1
    price = Decimal("5.00")


class CustomerGroupFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CustomerGroup

    tenant = factory.SubFactory(TenantFactory)
    name = factory.Sequence(lambda n: f"Group {n}")
    discount_percent = Decimal("10")


class CustomerPricingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CustomerPricing

    customer = factory.SubFactory(CustomerFactory)
    tenant = factory.SelfAttribute("customer.tenant")
    price_list = None
    group = None


class OverrideFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CustomerPriceOverride

    customer = factory.SubFactory(CustomerFactory)
    tenant = factory.SelfAttribute("customer.tenant")
    variant = factory.SubFactory(
        VariantFactory, product__category__tenant=factory.SelfAttribute("....tenant")
    )
    price = Decimal("4.00")
