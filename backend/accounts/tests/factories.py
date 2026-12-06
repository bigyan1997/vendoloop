import factory
from django.utils import timezone

from accounts.models import Customer, Membership, Role, User
from tenants.tests.factories import TenantFactory

TEST_PASSWORD = "correct-horse-battery"


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"person{n}@example.com")
    full_name = factory.Sequence(lambda n: f"Person {n}")
    email_verified_at = factory.LazyFunction(timezone.now)

    @factory.post_generation
    def password(obj, create, extracted, **kwargs):
        obj.set_password(extracted or TEST_PASSWORD)
        if create:
            obj.save()


class CustomerFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Customer

    tenant = factory.SubFactory(TenantFactory)
    business_name = factory.Sequence(lambda n: f"Café {n}")
    abn = "51824753556"
    phone = "02 9123 4567"
    street = "1 George St"
    suburb = "Sydney"
    state = "NSW"
    postcode = "2000"
    status = Customer.Status.APPROVED


class CafeMembershipFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Membership

    customer = factory.SubFactory(CustomerFactory)
    tenant = factory.SelfAttribute("customer.tenant")
    user = factory.SubFactory(UserFactory)
    role = Role.CUSTOMER_USER


class StaffMembershipFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Membership

    tenant = factory.SubFactory(TenantFactory)
    user = factory.SubFactory(UserFactory)
    role = Role.TENANT_OWNER
