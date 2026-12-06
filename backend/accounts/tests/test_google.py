import base64
import hashlib
import urllib.parse

import pytest
from django.core import mail
from django.test import override_settings

from accounts import google_auth
from accounts.models import AuditEvent, Customer, LoginSession, User
from accounts.tests.factories import CafeMembershipFactory, CustomerFactory, UserFactory
from accounts.tests.helpers import APP, host
from tenants.tests.factories import TenantFactory

START = "/api/v1/accounts/google/start"
CALLBACK = "/api/v1/accounts/google/callback"
COMPLETE = "/api/v1/accounts/google/complete"

pytestmark = pytest.mark.usefixtures("google_configured")


@pytest.fixture
def google_configured(settings):
    settings.GOOGLE_CLIENT_ID = "test-client.apps.googleusercontent.com"
    settings.GOOGLE_CLIENT_SECRET = "test-secret"


@pytest.fixture
def tenant():
    return TenantFactory(slug="northside", name="Northside Provisions")


@pytest.fixture
def google(monkeypatch):
    """Stands in for Google: records the code exchange, returns chosen claims."""
    fake = {"claims": {}, "exchanged": []}

    def exchange(code, verifier):
        fake["exchanged"].append((code, verifier))
        return "id-token"

    def verify(token):
        return fake["claims"]

    monkeypatch.setattr(google_auth, "exchange_code", exchange)
    monkeypatch.setattr(google_auth, "verify_id_token", verify)
    return fake


def start(client, tenant, ts="ok"):
    return client.get(START, {"tenant": tenant.slug, "ts": ts}, HTTP_HOST="localhost")


def google_params(response) -> dict:
    query = urllib.parse.urlparse(response["Location"]).query
    return dict(urllib.parse.parse_qsl(query))


def run_callback(client, tenant, google, claims, **params_override):
    started = start(client, tenant)
    params = google_params(started)
    google["claims"] = {"nonce": params["nonce"], "email_verified": True, **claims}
    query = {"code": "google-code", "state": params["state"], **params_override}
    return client.get(CALLBACK, query, HTTP_HOST="localhost")


def handoff_code(response) -> str:
    return response["Location"].split("#code=")[1]


def complete(client, tenant, code):
    return client.post(
        COMPLETE, {"code": code}, content_type="application/json", HTTP_HOST=host(tenant), **APP
    )


class TestStart:
    def test_redirects_to_google_with_pkce_state_and_nonce(self, client, tenant):
        response = start(client, tenant)

        assert response.status_code == 302
        assert response["Location"].startswith("https://accounts.google.com/")
        params = google_params(response)
        assert params["code_challenge_method"] == "S256"
        assert params["scope"] == "openid email profile"
        assert params["redirect_uri"] == "http://localhost:5174/api/v1/accounts/google/callback"
        assert len(params["state"]) > 30 and len(params["nonce"]) > 30
        cookie = response.cookies["vl_google_state"]
        assert cookie.value == params["state"] and cookie["httponly"]

    def test_only_from_the_central_address(self, client, tenant):
        response = client.get(START, {"tenant": tenant.slug, "ts": "ok"}, HTTP_HOST=host(tenant))
        assert response.status_code == 404

    def test_unknown_wholesaler(self, client):
        response = client.get(START, {"tenant": "nobody", "ts": "ok"}, HTTP_HOST="localhost")
        assert response.status_code == 404

    def test_bot_check_failure_goes_back_to_sign_in(self, client, tenant):
        response = start(client, tenant, ts="fail")
        assert response["Location"] == (
            "http://northside.localhost:5174/login#google_error=bot_check_failed"
        )

    def test_not_configured(self, client, tenant, settings):
        settings.GOOGLE_CLIENT_ID = ""
        response = start(client, tenant)
        assert response["Location"].endswith("#google_error=google_not_configured")


class TestCallback:
    def test_new_person_gets_a_login_without_a_password(self, client, tenant, google):
        response = run_callback(
            client, tenant, google, {"sub": "g-123", "email": "Sam@Gmail.com", "name": "Sam Lee"}
        )

        assert response["Location"].startswith("http://northside.localhost:5174/auth/google#code=")
        user = User.objects.get(email="sam@gmail.com")
        assert user.google_sub == "g-123"
        assert user.email_verified
        assert user.full_name == "Sam Lee"
        assert not user.has_usable_password()

    def test_sends_the_pkce_verifier_that_matches_the_challenge(self, client, tenant, google):
        started = start(client, tenant)
        params = google_params(started)
        google["claims"] = {
            "nonce": params["nonce"],
            "email_verified": True,
            "sub": "g",
            "email": "a@b.co",
        }
        client.get(CALLBACK, {"code": "c", "state": params["state"]}, HTTP_HOST="localhost")

        _code, verifier = google["exchanged"][0]
        expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
        assert expected.decode() == params["code_challenge"]

    def test_state_must_match_the_cookie(self, client, tenant, google):
        start(client, tenant)
        client.cookies["vl_google_state"] = "someone-elses-state"
        response = client.get(CALLBACK, {"code": "c", "state": "attacker"}, HTTP_HOST="localhost")

        assert "#google_error=google_sign_in_failed" in response["Location"]
        assert google["exchanged"] == []

    def test_state_works_only_once(self, client, tenant, google):
        started = start(client, tenant)
        params = google_params(started)
        google["claims"] = {
            "nonce": params["nonce"],
            "email_verified": True,
            "sub": "g",
            "email": "a@b.co",
        }
        query = {"code": "c", "state": params["state"]}
        client.get(CALLBACK, query, HTTP_HOST="localhost")
        client.cookies["vl_google_state"] = params["state"]

        again = client.get(CALLBACK, query, HTTP_HOST="localhost")

        assert "#google_error=" in again["Location"]

    def test_wrong_nonce_is_refused(self, client, tenant, google):
        response = run_callback(
            client, tenant, google, {"sub": "g", "email": "a@b.co", "nonce": "replayed"}
        )
        assert "#google_error=google_sign_in_failed" in response["Location"]
        assert not User.objects.exists()

    def test_unverified_google_email_is_refused(self, client, tenant, google):
        response = run_callback(
            client, tenant, google, {"sub": "g", "email": "a@b.co", "email_verified": False}
        )
        assert "#google_error=" in response["Location"]
        assert not User.objects.exists()

    def test_person_cancelling_at_google(self, client, tenant, google):
        response = run_callback(client, tenant, google, {}, error="access_denied")
        assert response["Location"] == (
            "http://northside.localhost:5174/login#google_error=google_sign_in_failed"
        )

    def test_never_redirects_anywhere_but_our_sites(self, client, tenant, google):
        response = run_callback(client, tenant, google, {"sub": "g", "email": "a@b.co"})
        assert response["Location"].startswith("http://northside.localhost:5174/")


class TestLinkingAccounts:
    def test_confirmed_password_account_is_linked(self, client, tenant, google):
        user = UserFactory(email="sam@cafe.com.au")
        run_callback(client, tenant, google, {"sub": "g-1", "email": "sam@cafe.com.au"})

        user.refresh_from_db()
        assert user.google_sub == "g-1"
        assert user.has_usable_password()  # their password still works too

    def test_unconfirmed_signup_with_same_email_is_taken_back_by_the_real_owner(
        self, client, tenant, google
    ):
        squatter = UserFactory(email="sam@cafe.com.au", email_verified_at=None)
        LoginSession.objects.create(user=squatter, device_id_hash="x")
        version = squatter.token_version

        run_callback(client, tenant, google, {"sub": "g-1", "email": "sam@cafe.com.au"})

        squatter.refresh_from_db()
        assert not squatter.has_usable_password()  # the squatter's password no longer works
        assert squatter.email_verified
        assert squatter.token_version == version + 1  # every old session signed out
        assert AuditEvent.objects.filter(action="account.claimed_by_google").exists()

    def test_returning_google_user_found_by_google_id(self, client, tenant, google):
        user = UserFactory(email="old@gmail.com", google_sub="g-1")
        run_callback(client, tenant, google, {"sub": "g-1", "email": "new@gmail.com"})
        assert User.objects.count() == 1
        user.refresh_from_db()
        assert user.email == "old@gmail.com"

    def test_pending_signup_confirmed_by_google_goes_to_the_wholesaler(
        self, client, tenant, google
    ):
        membership = CafeMembershipFactory(
            user__email="sam@cafe.com.au",
            user__email_verified_at=None,
            customer=CustomerFactory(tenant=tenant, status="unverified"),
        )
        run_callback(client, tenant, google, {"sub": "g-1", "email": "sam@cafe.com.au"})

        membership.customer.refresh_from_db()
        assert membership.customer.status == Customer.Status.PENDING

    def test_disabled_account_cannot_use_google(self, client, tenant, google):
        UserFactory(email="sam@cafe.com.au", is_active=False)
        response = run_callback(client, tenant, google, {"sub": "g", "email": "sam@cafe.com.au"})
        assert "#google_error=account_disabled" in response["Location"]


class TestComplete:
    def test_code_signs_in_on_the_wholesalers_site(self, client, tenant, google):
        callback = run_callback(client, tenant, google, {"sub": "g", "email": "sam@gmail.com"})

        response = complete(client, tenant, handoff_code(callback))

        assert response.status_code == 200
        assert response.json()["access"]
        assert response.json()["user"]["email"] == "sam@gmail.com"
        assert response.json()["membership"] is None  # next: the business details form
        assert "vl_refresh" in response.cookies

    def test_code_works_only_once(self, client, tenant, google):
        code = handoff_code(run_callback(client, tenant, google, {"sub": "g", "email": "a@b.co"}))
        complete(client, tenant, code)
        assert complete(client, tenant, code).status_code == 400

    def test_code_only_works_on_its_own_wholesalers_site(self, client, tenant, google):
        code = handoff_code(run_callback(client, tenant, google, {"sub": "g", "email": "a@b.co"}))
        other = TenantFactory()
        assert complete(client, other, code).status_code == 400

    def test_made_up_code_is_refused(self, client, tenant):
        assert complete(client, tenant, "made-up").status_code == 400

    def test_new_device_alert_applies_to_google_too(self, client, tenant, google):
        user = UserFactory(email="sam@gmail.com", google_sub="g")
        LoginSession.objects.create(user=user, device_id_hash="an-older-device")
        code = handoff_code(
            run_callback(client, tenant, google, {"sub": "g", "email": "sam@gmail.com"})
        )

        complete(client, tenant, code)

        assert mail.outbox and mail.outbox[-1].to == ["sam@gmail.com"]


@override_settings(GOOGLE_CLIENT_ID="cid")
def test_identity_token_checked_against_our_client_id(monkeypatch):
    seen = {}

    def fake_verify(token, request, audience):
        seen["audience"] = audience
        return {}

    monkeypatch.setattr(google_auth.google_id_token, "verify_oauth2_token", fake_verify)
    google_auth.verify_id_token("tok")
    assert seen["audience"] == "cid"
