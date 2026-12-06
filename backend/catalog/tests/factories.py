from decimal import Decimal

import factory

from catalog.models import Category, Product, Supplier, Unit, Variant
from tenants.tests.factories import TenantFactory


class SupplierFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Supplier

    tenant = factory.SubFactory(TenantFactory)
    name = factory.Sequence(lambda n: f"Supplier {n}")


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    tenant = factory.SubFactory(TenantFactory)
    name = factory.Sequence(lambda n: f"Category {n}")


class ProductFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Product

    category = factory.SubFactory(CategoryFactory)
    tenant = factory.SelfAttribute("category.tenant")
    name = factory.Sequence(lambda n: f"Product {n}")


class VariantFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Variant

    product = factory.SubFactory(ProductFactory)
    tenant = factory.SelfAttribute("product.tenant")
    sku = factory.Sequence(lambda n: f"SKU-{n}")
    name = "Single"
    unit = Unit.EACH
    base_price = Decimal("6.50")
    gst_applicable = False
