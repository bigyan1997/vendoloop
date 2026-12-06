import pytest
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from accounts.audit import record
from accounts.models import AuditEvent, Customer, Membership, Role, User
from accounts.tests.factories import (
    CafeMembershipFactory,
    CustomerFactory,
    StaffMembershipFactory,
    UserFactory,
)
from config.settings import base
from tenants.tests.factories import TenantFactory


def test_real_settings_hash_passwords_with_argon2():
    # Tests use a fast hasher; production and dev must use Argon2.
    assert base.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")


def test_password_minimum_is_ten_characters():
    min_length = next(
        v["OPTIONS"]["min_length"]
        for v in base.AUTH_PASSWORD_VALIDATORS
        if v["NAME"].endswith("MinimumLengthValidator")
    )
    assert min_length == 10


def test_user_model_is_ours():
    assert settings.AUTH_USER_MODEL == "accounts.User"


@pytest.mark.django_db
class TestUser:
    def test_email_is_stored_lowercase(self):
        user = User.objects.create_user("Sam@LittleBean.com.au", "a-long-password", full_name="Sam")
        assert user.email == "sam@littlebean.com.au"

    def test_same_email_in_different_case_is_the_same_login(self):
        User.objects.create_user("sam@littlebean.com.au", "a-long-password", full_name="Sam")
        with pytest.raises(IntegrityError):
            User.objects.create_user("SAM@littlebean.com.au", "a-long-password", full_name="Sam")

    def test_can_log_in_by_email_any_case(self, client):
        UserFactory(email="sam@littlebean.com.au")
        assert User.objects.get_by_natural_key("SAM@LittleBean.com.au").email == (
            "sam@littlebean.com.au"
        )

    def test_user_without_password_cannot_use_one(self):
        user = User.objects.create_user("google@example.com", None, full_name="G")
        assert not user.has_usable_password()

    def test_new_users_are_not_verified(self):
        user = User.objects.create_user("new@example.com", "a-long-password", full_name="N")
        assert user.email_verified is False


@pytest.mark.django_db
class TestCustomer:
    def test_only_approved_customers_can_order(self):
        for status in Customer.Status:
            customer = CustomerFactory(status=status)
            assert customer.can_order is (status == Customer.Status.APPROVED)

    def test_address_and_abn_are_validated(self):
        customer = CustomerFactory.build(
            tenant=TenantFactory(), abn="12345678901", postcode="200", phone="abc"
        )
        with pytest.raises(ValidationError) as error:
            customer.full_clean()
        assert {"abn", "postcode", "phone"} <= set(error.value.message_dict)


@pytest.mark.django_db
class TestMembership:
    def test_one_membership_per_person_per_wholesaler(self):
        membership = StaffMembershipFactory()
        with pytest.raises(IntegrityError):
            Membership.objects.create(
                tenant=membership.tenant, user=membership.user, role=Role.TENANT_STAFF
            )

    def test_same_person_can_belong_to_two_wholesalers(self):
        user = UserFactory()
        CafeMembershipFactory(user=user)
        CafeMembershipFactory(user=user)
        assert user.memberships.count() == 2

    def test_cafe_user_needs_a_customer(self):
        with pytest.raises(IntegrityError):
            Membership.objects.create(
                tenant=TenantFactory(), user=UserFactory(), role=Role.CUSTOMER_USER
            )

    def test_staff_cannot_be_linked_to_a_customer(self):
        customer = CustomerFactory()
        with pytest.raises(IntegrityError):
            Membership.objects.create(
                tenant=customer.tenant,
                user=UserFactory(),
                role=Role.TENANT_STAFF,
                customer=customer,
            )

    def test_admin_roles(self):
        assert StaffMembershipFactory(role=Role.TENANT_OWNER).is_admin
        assert StaffMembershipFactory(role=Role.TENANT_STAFF).is_admin
        assert not CafeMembershipFactory().is_admin


@pytest.mark.django_db
class TestTenantIsolation:
    def test_customers_are_only_visible_to_their_wholesaler(self):
        alpha_cafe = CustomerFactory()
        CustomerFactory()  # belongs to another wholesaler

        assert list(Customer.objects.for_tenant(alpha_cafe.tenant)) == [alpha_cafe]

    def test_memberships_are_only_visible_to_their_wholesaler(self):
        user = UserFactory()
        alpha = CafeMembershipFactory(user=user)
        CafeMembershipFactory(user=user)

        assert list(Membership.objects.for_tenant(alpha.tenant)) == [alpha]


@pytest.mark.django_db
def test_audit_record_captures_who_what_where(rf):
    customer = CustomerFactory()
    actor = UserFactory()
    request = rf.get("/", REMOTE_ADDR="203.0.113.7")

    event = record(
        "customer.approved", tenant=customer.tenant, actor=actor, target=customer, request=request
    )

    assert AuditEvent.objects.get() == event
    assert event.target_type == "Customer"
    assert event.target_id == str(customer.pk)
    assert event.ip_address == "203.0.113.7"
