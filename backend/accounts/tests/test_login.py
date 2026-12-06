from datetime import timedelta

import pytest
from django.conf import settings
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from accounts.models import AuditEvent, LoginSession
from accounts.sessions import sign_out_everywhere
from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory, UserFactory
from accounts.tests.helpers import APP, bearer, host, login, refresh, refresh_cookie
from tenants.tests.factories import TenantFactory

ME = "/api/v1/accounts/me"


@pytest.fixture
def cafe_user():
    return CafeMembershipFactory(user__email="sam@littlebean.com.au")


class TestLogin:
    def test_success_returns_access_token_and_sets_secure_refresh_cookie(self, client, cafe_user):
        response = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)

        assert response.status_code == 200
        assert response.json()["access"]
        assert response.json()["membership"]["customer"]["status"] == "approved"
        cookie = response.cookies[settings.REFRESH_COOKIE["name"]]
        assert cookie["httponly"] is True
        assert cookie["samesite"] == "Strict"
        assert cookie["path"] == "/api/v1/accounts/"
        # The refresh token must never appear in the JSON body (JavaScript can't read it).
        assert "refresh" not in response.json()

    def test_email_is_case_insensitive(self, client, cafe_user):
        response = login(client, cafe_user.tenant, "SAM@LittleBean.com.au", TEST_PASSWORD)
        assert response.status_code == 200

    def test_wrong_password_and_unknown_email_get_the_same_answer(self, client, cafe_user):
        wrong = login(client, cafe_user.tenant, "sam@littlebean.com.au", "not-the-password")
        unknown = login(client, cafe_user.tenant, "nobody@example.com", "not-the-password")

        assert wrong.status_code == unknown.status_code == 401
        assert wrong.json() == unknown.json()
        assert AuditEvent.objects.filter(action="login.failed").count() == 2

    def test_unverified_email_cannot_sign_in(self, client):
        membership = CafeMembershipFactory(user__email_verified_at=None)
        response = login(client, membership.tenant, membership.user.email, TEST_PASSWORD)

        assert response.status_code == 403
        assert response.json()["code"] == "email_not_verified"

    def test_inactive_user_cannot_sign_in(self, client):
        membership = CafeMembershipFactory(user__is_active=False)
        response = login(client, membership.tenant, membership.user.email, TEST_PASSWORD)
        assert response.status_code == 401

    def test_requires_the_app_header(self, client, cafe_user):
        response = client.post(
            "/api/v1/accounts/login",
            {"email": "sam@littlebean.com.au", "password": TEST_PASSWORD},
            content_type="application/json",
            HTTP_HOST=host(cafe_user.tenant),
        )
        assert response.status_code == 403

    def test_success_is_audited_and_starts_a_session(self, client, cafe_user):
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)

        assert AuditEvent.objects.filter(action="login.succeeded").count() == 1
        assert LoginSession.objects.filter(user=cafe_user.user).count() == 1


class TestTokensAreLockedToOneSite:
    def test_northside_token_is_rejected_on_bakehouse(self, client):
        user = UserFactory()
        northside = CafeMembershipFactory(user=user)
        bakehouse = CafeMembershipFactory(user=user)
        access = login(client, northside.tenant, user.email, TEST_PASSWORD).json()["access"]

        assert client.get(ME, HTTP_HOST=host(northside.tenant), **bearer(access)).status_code == 200
        wrong_site = client.get(ME, HTTP_HOST=host(bakehouse.tenant), **bearer(access))
        assert wrong_site.status_code == 401

    def test_root_domain_token_is_rejected_on_a_wholesaler_site(self, client, cafe_user):
        access = login(client, None, "sam@littlebean.com.au", TEST_PASSWORD).json()["access"]
        response = client.get(ME, HTTP_HOST=host(cafe_user.tenant), **bearer(access))
        assert response.status_code == 401

    def test_refresh_cookie_from_another_site_is_rejected(self, client):
        user = UserFactory()
        northside = CafeMembershipFactory(user=user)
        bakehouse = CafeMembershipFactory(user=user)
        login(client, northside.tenant, user.email, TEST_PASSWORD)

        assert refresh(client, bakehouse.tenant).status_code == 401


class TestRefresh:
    def test_refresh_rotates_the_token(self, client, cafe_user):
        first = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        old_cookie = refresh_cookie(first)

        response = refresh(client, cafe_user.tenant)

        assert response.status_code == 200
        assert response.json()["access"]
        assert refresh_cookie(response) != old_cookie
        assert BlacklistedToken.objects.count() == 1

    def test_old_refresh_token_cannot_be_used_again(self, client, cafe_user):
        first = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        old_cookie = refresh_cookie(first)
        refresh(client, cafe_user.tenant)

        client.cookies[settings.REFRESH_COOKIE["name"]] = old_cookie
        assert refresh(client, cafe_user.tenant).status_code == 401

    def test_reusing_an_old_token_later_signs_out_everywhere(self, client, cafe_user):
        first = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        old_cookie = refresh_cookie(first)
        refresh(client, cafe_user.tenant)
        # Pretend the rotation happened a while ago, so this isn't a two-tab race.
        BlacklistedToken.objects.update(blacklisted_at=timezone.now() - timedelta(minutes=5))
        version_before = cafe_user.user.token_version

        client.cookies[settings.REFRESH_COOKIE["name"]] = old_cookie
        refresh(client, cafe_user.tenant)

        cafe_user.user.refresh_from_db()
        assert cafe_user.user.token_version == version_before + 1
        assert not LoginSession.objects.filter(user=cafe_user.user, revoked_at=None).exists()

    def test_refresh_without_cookie_fails(self, client, cafe_user):
        assert refresh(client, cafe_user.tenant).status_code == 401

    def test_refresh_requires_the_app_header(self, client, cafe_user):
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        response = client.post("/api/v1/accounts/token/refresh", HTTP_HOST=host(cafe_user.tenant))
        assert response.status_code == 403


class TestSignOut:
    def test_logout_stops_the_refresh_token(self, client, cafe_user):
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        cookie = client.cookies[settings.REFRESH_COOKIE["name"]].value

        response = client.post("/api/v1/accounts/logout", HTTP_HOST=host(cafe_user.tenant), **APP)
        assert response.status_code == 204

        client.cookies[settings.REFRESH_COOKIE["name"]] = cookie
        assert refresh(client, cafe_user.tenant).status_code == 401

    def test_sign_out_everywhere_stops_access_tokens_immediately(self, client, cafe_user):
        access = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD).json()[
            "access"
        ]

        sign_out_everywhere(cafe_user.user)

        response = client.get(ME, HTTP_HOST=host(cafe_user.tenant), **bearer(access))
        assert response.status_code == 401
        assert refresh(client, cafe_user.tenant).status_code == 401


class TestMe:
    def test_requires_sign_in(self, client, cafe_user):
        assert client.get(ME, HTTP_HOST=host(cafe_user.tenant)).status_code == 401

    def test_user_without_membership_here_gets_null_membership(self, client):
        user = UserFactory()
        other_site = TenantFactory()
        access = login(client, other_site, user.email, TEST_PASSWORD).json()["access"]

        data = client.get(ME, HTTP_HOST=host(other_site), **bearer(access)).json()

        assert data["user"]["email"] == user.email
        assert data["membership"] is None


class TestNewSignInAlert:
    def test_no_alert_on_the_first_ever_sign_in(self, client, cafe_user):
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        assert len(mail.outbox) == 0

    def test_same_device_does_not_alert_again(self, client, cafe_user):
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        assert len(mail.outbox) == 0

    def test_new_device_gets_an_alert_email(self, client, cafe_user):
        login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)
        client.cookies.clear()  # a different browser

        login(
            client,
            cafe_user.tenant,
            "sam@littlebean.com.au",
            TEST_PASSWORD,
            HTTP_USER_AGENT="Firefox on Windows",
        )

        assert len(mail.outbox) == 1
        assert mail.outbox[0].to == ["sam@littlebean.com.au"]
        assert "Firefox on Windows" in mail.outbox[0].body
        assert cafe_user.tenant.name in mail.outbox[0].body


class TestRateLimits:
    @override_settings(THROTTLE_RATES={**settings.THROTTLE_RATES, "login_email": "3/h"})
    def test_too_many_attempts_for_one_email_are_blocked(self, client, cafe_user):
        for _ in range(3):
            login(client, cafe_user.tenant, "sam@littlebean.com.au", "wrong-password")

        response = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)

        assert response.status_code == 429

    @override_settings(THROTTLE_RATES={**settings.THROTTLE_RATES, "login_ip": "3/m"})
    def test_too_many_attempts_from_one_ip_are_blocked(self, client, cafe_user):
        for n in range(3):
            login(client, cafe_user.tenant, f"guess{n}@example.com", "wrong-password")

        response = login(client, cafe_user.tenant, "sam@littlebean.com.au", TEST_PASSWORD)

        assert response.status_code == 429
