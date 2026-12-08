import re

import pytest
from django.conf import settings
from django.core import mail
from django.test import override_settings

from accounts.models import AuditEvent, Customer, Membership, User
from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory, UserFactory
from accounts.tests.helpers import APP, bearer, host, login
from tenants.tests.factories import TenantFactory

SIGNUP = "/api/v1/accounts/signup"
VERIFY = "/api/v1/accounts/verify-email"
APPLY = "/api/v1/accounts/apply"

BUSINESS = {
    "business_name": "Little Bean Café",
    "abn": "51 824 753 556",
    "phone": "02 9123 4567",
    "street": "1 George St",
    "suburb": "Sydney",
    "state": "NSW",
    "postcode": "2000",
}


def signup_data(**overrides):
    return {
        **BUSINESS,
        "contact_name": "Sam Lee",
        "email": "sam@littlebean.com.au",
        "password": "a-long-unique-password",
        "turnstile_token": "ok",
        **overrides,
    }


def post(client, tenant, url, data, **extra):
    return client.post(
        url, data, content_type="application/json", HTTP_HOST=host(tenant), **APP, **extra
    )


def link_token(email_message) -> str:
    return re.search(r"#token=(\S+)", email_message.body).group(1)


@pytest.fixture
def tenant():
    return TenantFactory(name="Northside Provisions")


@pytest.fixture
def owner(tenant):
    from accounts.tests.factories import StaffMembershipFactory

    return StaffMembershipFactory(tenant=tenant, user__email="owner@northside.com.au")


class TestSignup:
    def test_new_signup_creates_unverified_login_and_application(self, client, tenant):
        response = post(client, tenant, SIGNUP, signup_data())

        assert response.status_code == 202
        user = User.objects.get(email="sam@littlebean.com.au")
        assert not user.email_verified
        assert user.full_name == "Sam Lee"
        customer = Customer.objects.for_tenant(tenant).get()
        assert customer.status == Customer.Status.UNVERIFIED
        assert customer.abn == "51824753556"  # spaces removed
        assert Membership.objects.get(user=user).customer == customer

    def test_abn_with_dashes_is_accepted(self, client, tenant):
        response = post(client, tenant, SIGNUP, signup_data(abn="51-824-753-556"))
        assert response.status_code == 202
        assert Customer.objects.for_tenant(tenant).get().abn == "51824753556"

    def test_sends_a_confirmation_link_on_the_wholesalers_site(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data())

        assert len(mail.outbox) == 1
        body = mail.outbox[0].body
        assert f"http://{tenant.slug}.localhost:5174/verify-email#token=" in body

    def test_existing_email_gets_the_same_reply_and_changes_nothing(self, client, tenant):
        UserFactory(email="sam@littlebean.com.au")
        response = post(client, tenant, SIGNUP, signup_data())
        fresh = post(client, tenant, SIGNUP, signup_data(email="new@cafe.com.au"))

        assert response.status_code == fresh.status_code == 202
        assert response.json() == fresh.json()
        assert not Customer.objects.filter(memberships__user__email="sam@littlebean.com.au")
        # The real owner is told by email instead.
        assert "already have a Vendoloop login" in mail.outbox[0].subject

    def test_unverified_user_cannot_sign_in_yet(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data())
        response = login(client, tenant, "sam@littlebean.com.au", "a-long-unique-password")
        assert response.json()["code"] == "email_not_verified"

    @pytest.mark.parametrize(
        "field, value",
        [
            ("abn", "12345678901"),
            ("postcode", "200"),
            ("phone", "call me"),
            ("state", "XYZ"),
            ("email", "not-an-email"),
            ("password", "short"),
            ("password", "1234567890123"),
        ],
    )
    def test_bad_input_is_refused_with_field_errors(self, client, tenant, field, value):
        response = post(client, tenant, SIGNUP, signup_data(**{field: value}))
        assert response.status_code == 400
        assert field in response.json()

    def test_password_similar_to_email_is_refused(self, client, tenant):
        response = post(client, tenant, SIGNUP, signup_data(password="sam@littlebean.com.au1"))
        assert "password" in response.json()

    def test_breached_password_is_refused(self, client, tenant):
        response = post(client, tenant, SIGNUP, signup_data(password="breached-password-123"))
        assert "data breach" in str(response.json()["password"])

    def test_bot_check_failure_is_refused(self, client, tenant):
        response = post(client, tenant, SIGNUP, signup_data(turnstile_token="fail"))
        assert response.status_code == 400
        assert not User.objects.exists()

    def test_honeypot_bots_get_a_fake_success(self, client, tenant):
        response = post(client, tenant, SIGNUP, signup_data(website="http://spam.example"))
        assert response.status_code == 202
        assert not User.objects.exists()
        assert len(mail.outbox) == 0

    def test_cannot_sign_up_on_vendoloops_own_site(self, client):
        response = client.post(
            SIGNUP, signup_data(), content_type="application/json", HTTP_HOST="localhost", **APP
        )
        assert response.status_code == 404

    @override_settings(THROTTLE_RATES={**settings.THROTTLE_RATES, "signup_ip": "2/h"})
    def test_signups_are_rate_limited(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data(email="a@cafe.com.au"))
        post(client, tenant, SIGNUP, signup_data(email="b@cafe.com.au"))
        assert post(client, tenant, SIGNUP, signup_data(email="c@cafe.com.au")).status_code == 429


class TestConfirmEmail:
    def test_confirming_moves_the_application_to_the_wholesaler(self, client, tenant, owner):
        post(client, tenant, SIGNUP, signup_data())
        token = link_token(mail.outbox[0])

        response = post(client, tenant, VERIFY, {"token": token})

        assert response.status_code == 200
        assert User.objects.get(email="sam@littlebean.com.au").email_verified
        assert Customer.objects.for_tenant(tenant).get().status == Customer.Status.PENDING
        # The wholesaler's team is told.
        assert mail.outbox[-1].to == ["owner@northside.com.au"]
        assert "Little Bean Café" in mail.outbox[-1].subject

    def test_can_sign_in_after_confirming(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data())
        post(client, tenant, VERIFY, {"token": link_token(mail.outbox[0])})

        response = login(client, tenant, "sam@littlebean.com.au", "a-long-unique-password")

        assert response.status_code == 200
        customer = response.json()["membership"]["customer"]
        assert customer["status"] == "pending"
        assert customer["can_order"] is False

    def test_clicking_twice_is_fine(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data())
        token = link_token(mail.outbox[0])
        post(client, tenant, VERIFY, {"token": token})
        assert post(client, tenant, VERIFY, {"token": token}).status_code == 200

    def test_tampered_token_is_refused(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data())
        token = link_token(mail.outbox[0])
        response = post(client, tenant, VERIFY, {"token": token[:-2] + "xx"})
        assert response.status_code == 400

    def test_resend_gives_the_same_reply_for_any_email(self, client, tenant):
        post(client, tenant, SIGNUP, signup_data())
        mail.outbox.clear()
        resend = "/api/v1/accounts/resend-verification"

        known = post(
            client, tenant, resend, {"email": "sam@littlebean.com.au", "turnstile_token": "ok"}
        )
        unknown = post(client, tenant, resend, {"email": "who@x.com", "turnstile_token": "ok"})

        assert known.json() == unknown.json()
        assert len(mail.outbox) == 1  # only the real, unconfirmed one gets an email


class TestApplyAsExistingUser:
    def test_someone_ordering_elsewhere_can_apply_here(self, client, tenant, owner):
        user = UserFactory()
        CafeMembershipFactory(user=user)  # approved at another wholesaler
        access = login(client, tenant, user.email, TEST_PASSWORD).json()["access"]

        response = post(client, tenant, APPLY, BUSINESS, **bearer(access))

        assert response.status_code == 201
        assert response.json()["status"] == "pending"
        assert Customer.objects.for_tenant(tenant).get().status == Customer.Status.PENDING
        assert mail.outbox[-1].to == ["owner@northside.com.au"]

    def test_cannot_apply_twice(self, client, tenant):
        membership = CafeMembershipFactory(customer__tenant=tenant, customer__status="pending")
        access = login(client, tenant, membership.user.email, TEST_PASSWORD).json()["access"]

        response = post(client, tenant, APPLY, BUSINESS, **bearer(access))

        assert response.json()["code"] == "already_applied"

    def test_rejected_cafe_cannot_reapply(self, client, tenant):
        membership = CafeMembershipFactory(customer__tenant=tenant, customer__status="rejected")
        access = login(client, tenant, membership.user.email, TEST_PASSWORD).json()["access"]

        response = post(client, tenant, APPLY, BUSINESS, **bearer(access))

        assert response.status_code == 403
        assert response.json()["code"] == "application_rejected"

    def test_requires_sign_in(self, client, tenant):
        assert post(client, tenant, APPLY, BUSINESS).status_code == 401


@pytest.mark.django_db
def test_signup_is_audited(client, tenant):
    post(client, tenant, SIGNUP, signup_data())
    assert AuditEvent.objects.filter(action="signup.created", tenant=tenant).exists()
