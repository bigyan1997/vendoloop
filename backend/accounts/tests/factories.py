import factory
from django.utils import timezone

from accounts.models import Customer, Membership, Role, TwoFactorDevice, User
from common import crypto
from tenants.tests.factories import TenantFactory

TEST_PASSWORD = "correct-horse-battery"
TEST_TOTP_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"


def give_two_factor(user) -> TwoFactorDevice:
    device, _ = TwoFactorDevice.objects.get_or_create(
        user=user,
        defaults={
            "secret_encrypted": crypto.encrypt(TEST_TOTP_SECRET),
            "confirmed_at": timezone.now(),
        },
    )
    return device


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
    """Owners/staff have two-factor on by default (it's required for them).
    Pass two_factor=False to get one who hasn't set it up yet."""

    class Meta:
        model = Membership
        skip_postgeneration_save = True

    tenant = factory.SubFactory(TenantFactory)
    user = factory.SubFactory(UserFactory)
    role = Role.TENANT_OWNER

    @factory.post_generation
    def two_factor(obj, create, extracted, **kwargs):
        if create and extracted is not False:
            give_two_factor(obj.user)
