import re

import pytest
from django.core import mail

from accounts.models import AuditEvent, Customer, User
from accounts.tests.factories import (
    TEST_PASSWORD,
    CafeMembershipFactory,
    CustomerFactory,
    UserFactory,
)
from accounts.tests.helpers import APP, bearer, host, login, refresh
from tenants.tests.factories import TenantFactory

RESET = "/api/v1/accounts/password-reset"
CONFIRM = "/api/v1/accounts/password-reset/confirm"
CHANGE = "/api/v1/accounts/password-change"
NEW = "Granite-lantern-meadow-4"


@pytest.fixture
def member():
    return CafeMembershipFactory(user__email="sam@littlebean.com.au")


def post(client, tenant, url, data, access=None):
    extra = bearer(access) if access else {}
    return client.post(
        url, data, content_type="application/json", HTTP_HOST=host(tenant), **APP, **extra
    )


def reset_link_parts():
    match = re.search(r"reset-password#uid=([^&\s]+)&token=(\S+)", mail.outbox[-1].body)
    return match.group(1), match.group(2)


def ask_for_reset(client, tenant, email="sam@littlebean.com.au"):
    return post(client, tenant, RESET, {"email": email, "turnstile_token": "ok"})


class TestForgotPassword:
    def test_same_reply_for_known_and_unknown_emails(self, client, member):
        known = ask_for_reset(client, member.tenant)
        unknown = ask_for_reset(client, member.tenant, "nobody@example.com")

        assert known.status_code == unknown.status_code == 202
        assert known.json() == unknown.json()
        assert len(mail.outbox) == 1
        assert f"http://{host(member.tenant)}:5174/reset-password#uid=" in mail.outbox[0].body

    def test_bot_check_is_required(self, client, member):
        response = post(
            client,
            member.tenant,
            RESET,
            {"email": "sam@littlebean.com.au", "turnstile_token": "fail"},
        )
        assert response.status_code == 400
        assert not mail.outbox

    def test_reset_sets_the_password_and_signs_out_everywhere(self, client, member):
        login(client, member.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        version = member.user.token_version
        ask_for_reset(client, member.tenant)
        uid, token = reset_link_parts()

        response = post(
            client, member.tenant, CONFIRM, {"uid": uid, "token": token, "new_password": NEW}
        )

        assert response.status_code == 200
        member.user.refresh_from_db()
        assert member.user.check_password(NEW)
        assert member.user.token_version == version + 1
        assert refresh(client, member.tenant).status_code == 401  # old session is gone
        assert "password was changed" in mail.outbox[-1].subject
        assert AuditEvent.objects.filter(action="password.reset").exists()

    def test_link_works_only_once(self, client, member):
        ask_for_reset(client, member.tenant)
        uid, token = reset_link_parts()
        post(client, member.tenant, CONFIRM, {"uid": uid, "token": token, "new_password": NEW})

        again = post(
            client, member.tenant, CONFIRM, {"uid": uid, "token": token, "new_password": NEW + "x"}
        )
        assert again.json()["code"] == "reset_link_invalid"

    def test_tampered_link_is_refused(self, client, member):
        ask_for_reset(client, member.tenant)
        uid, token = reset_link_parts()
        response = post(
            client,
            member.tenant,
            CONFIRM,
            {"uid": uid, "token": token[:-1] + "0", "new_password": NEW},
        )
        assert response.json()["code"] == "reset_link_invalid"

    def test_weak_new_password_is_refused(self, client, member):
        ask_for_reset(client, member.tenant)
        uid, token = reset_link_parts()
        response = post(
            client, member.tenant, CONFIRM, {"uid": uid, "token": token, "new_password": "short"}
        )
        assert "new_password" in response.json()
        member.user.refresh_from_db()
        assert member.user.check_password(TEST_PASSWORD)

    def test_reset_confirms_an_unconfirmed_email(self, client):
        tenant = TenantFactory()
        membership = CafeMembershipFactory(
            user__email="new@cafe.com.au",
            user__email_verified_at=None,
            customer=CustomerFactory(tenant=tenant, status="unverified"),
        )
        ask_for_reset(client, tenant, "new@cafe.com.au")
        uid, token = reset_link_parts()

        post(client, tenant, CONFIRM, {"uid": uid, "token": token, "new_password": NEW})

        membership.user.refresh_from_db()
        membership.customer.refresh_from_db()
        assert membership.user.email_verified
        assert membership.customer.status == Customer.Status.PENDING

    def test_google_only_user_can_set_a_first_password(self, client, member):
        google_user = UserFactory(email="g@gmail.com")
        google_user.set_unusable_password()
        google_user.save()
        ask_for_reset(client, member.tenant, "g@gmail.com")
        uid, token = reset_link_parts()

        post(client, member.tenant, CONFIRM, {"uid": uid, "token": token, "new_password": NEW})

        google_user.refresh_from_db()
        assert google_user.check_password(NEW)


class TestChangePassword:
    def _signed_in(self, client, member):
        return login(client, member.tenant, "sam@littlebean.com.au", TEST_PASSWORD).json()["access"]

    def test_change_keeps_this_device_signed_in_and_signs_out_the_rest(self, client, member):
        old_access = self._signed_in(client, member)

        response = post(
            client,
            member.tenant,
            CHANGE,
            {"current_password": TEST_PASSWORD, "new_password": NEW},
            old_access,
        )

        assert response.status_code == 200
        new_access = response.json()["access"]
        me = "/api/v1/accounts/me"
        assert (
            client.get(me, HTTP_HOST=host(member.tenant), **bearer(old_access)).status_code == 401
        )
        assert (
            client.get(me, HTTP_HOST=host(member.tenant), **bearer(new_access)).status_code == 200
        )
        assert refresh(client, member.tenant).status_code == 200  # the new cookie works
        assert "password was changed" in mail.outbox[-1].subject

    def test_wrong_current_password(self, client, member):
        access = self._signed_in(client, member)
        response = post(
            client,
            member.tenant,
            CHANGE,
            {"current_password": "nope-nope", "new_password": NEW},
            access,
        )
        assert response.json()["code"] == "wrong_current_password"
        assert AuditEvent.objects.filter(action="password.change_failed").exists()

    def test_requires_sign_in(self, client, member):
        response = post(
            client, member.tenant, CHANGE, {"current_password": TEST_PASSWORD, "new_password": NEW}
        )
        assert response.status_code == 401

    def test_google_only_user_is_told_to_use_forgot_password(self, client, member):
        access = self._signed_in(client, member)
        User.objects.filter(pk=member.user.pk).update(password="!unusable")
        response = post(
            client, member.tenant, CHANGE, {"current_password": "", "new_password": NEW}, access
        )
        assert response.status_code == 400
