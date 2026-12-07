import factory

from tenants.models import Plan, Tenant


class PlanFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Plan

    code = factory.Sequence(lambda n: f"test-plan-{n}")
    name = factory.Sequence(lambda n: f"Test plan {n}")
    limits = factory.LazyFunction(
        lambda: {"customers": 30, "products": None, "price_lists": None, "pages": None}
    )
    features = factory.LazyFunction(lambda: {"xero": True, "custom_domain": False})


class TenantFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Tenant

    name = factory.Sequence(lambda n: f"Wholesaler {n}")
    slug = factory.Sequence(lambda n: f"wholesaler-{n}")
    plan = factory.SubFactory(PlanFactory)
