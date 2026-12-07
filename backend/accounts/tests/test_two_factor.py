import pytest
from django.core import mail

from accounts import two_factor
from accounts.models import AuditEvent, BackupCode, LoginSession, Role, TwoFactorDevice
from accounts.tests.factories import (
    TEST_PASSWORD,
    TEST_TOTP_SECRET,
    CafeMembershipFactory,
    StaffMembershipFactory,
    UserFactory,
    give_two_factor,
)
from accounts.tests.helpers import APP, bearer, fresh_code, host, login

LOGIN_2FA = "/api/v1/accounts/login/2fa"
CUSTOMERS = "/api/v1/accounts/customers"


def post(client, tenant, url, data=None, access=None):
    extra = bearer(access) if access else {}
    return client.post(
        url, data or {}, content_type="application/json", HTTP_HOST=host(tenant), **APP, **extra
    )


class TestTotpMaths:
    def test_matches_the_rfc_6238_test_vector(self):
        # RFC 6238 appendix B: secret "12345678901234567890", T=59s → 94287082 (8 digits).
        import base64

        secret = base64.b32encode(b"12345678901234567890").decode()
        assert two_factor.code_at(secret, 59 // 30) == "287082"  # last 6 digits

    def test_allows_one_step_of_clock_drift(self):
        now = 1_000_000.0
        step = two_factor.current_step(now)
        previous = two_factor.code_at(TEST_TOTP_SECRET, step - 1)
        too_old = two_factor.code_at(TEST_TOTP_SECRET, step - 2)
        assert two_factor.matching_step(TEST_TOTP_SECRET, previous, now) == step - 1
        assert two_factor.matching_step(TEST_TOTP_SECRET, too_old, now) is None

    def test_rejects_junk(self):
        assert two_factor.matching_step(TEST_TOTP_SECRET, "12ab56") is None
        assert two_factor.matching_step(TEST_TOTP_SECRET, "") is None


class TestSigningInWithTwoFactor:
    @pytest.fixture
    def cafe(self):
        membership = CafeMembershipFactory(user__email="sam@cafe.com.au")
        give_two_factor(membership.user)
        return membership

    def _password_step(self, client, cafe):
        return login(client, cafe.tenant, "sam@cafe.com.au", TEST_PASSWORD, auto_two_factor=False)

    def test_password_alone_gives_a_challenge_not_tokens(self, client, cafe):
        response = self._password_step(client, cafe)

        assert response.json()["two_factor_required"] is True
        assert "access" not in response.json()
        assert "vl_refresh" not in response.cookies
        assert not LoginSession.objects.exists()

    def test_right_code_signs_in(self, client, cafe):
        challenge = self._password_step(client, cafe).json()["challenge"]
        response = post(
            client,
            cafe.tenant,
            LOGIN_2FA,
            {"challenge": challenge, "code": fresh_code("sam@cafe.com.au")},
        )
        assert response.status_code == 200 and response.json()["access"]

    def test_wrong_code_is_refused_and_audited(self, client, cafe):
        challenge = self._password_step(client, cafe).json()["challenge"]
        response = post(client, cafe.tenant, LOGIN_2FA, {"challenge": challenge, "code": "000000"})
        assert response.status_code == 400
        assert AuditEvent.objects.filter(action="login.two_factor_failed").exists()

    def test_challenge_dies_after_five_wrong_codes(self, client, cafe):
        challenge = self._password_step(client, cafe).json()["challenge"]
        for _ in range(5):
            post(client, cafe.tenant, LOGIN_2FA, {"challenge": challenge, "code": "000000"})
        response = post(
            client,
            cafe.tenant,
            LOGIN_2FA,
            {"challenge": challenge, "code": fresh_code("sam@cafe.com.au")},
        )
        assert response.json()["code"] == "two_factor_challenge_invalid"

    def test_challenge_works_once(self, client, cafe):
        challenge = self._password_step(client, cafe).json()["challenge"]
        post(
            client,
            cafe.tenant,
            LOGIN_2FA,
            {"challenge": challenge, "code": fresh_code("sam@cafe.com.au")},
        )
        again = post(
            client,
            cafe.tenant,
            LOGIN_2FA,
            {"challenge": challenge, "code": fresh_code("sam@cafe.com.au")},
        )
        assert again.status_code == 401

    def test_same_code_cannot_be_used_twice(self, client, cafe):
        code = fresh_code("sam@cafe.com.au")
        first = self._password_step(client, cafe).json()["challenge"]
        post(client, cafe.tenant, LOGIN_2FA, {"challenge": first, "code": code})
        second = self._password_step(client, cafe).json()["challenge"]
        response = post(client, cafe.tenant, LOGIN_2FA, {"challenge": second, "code": code})
        assert "already used" in response.json()["detail"]

    def test_challenge_only_works_on_its_own_site(self, client, cafe):
        challenge = self._password_step(client, cafe).json()["challenge"]
        other = CafeMembershipFactory().tenant
        response = post(
            client,
            other,
            LOGIN_2FA,
            {"challenge": challenge, "code": fresh_code("sam@cafe.com.au")},
        )
        assert response.status_code == 401

    def test_backup_code_works_once_and_sends_an_alert(self, client, cafe):
        codes = two_factor.new_backup_codes(cafe.user)
        challenge = self._password_step(client, cafe).json()["challenge"]

        response = post(client, cafe.tenant, LOGIN_2FA, {"challenge": challenge, "code": codes[0]})

        assert response.status_code == 200
        assert "backup code was used" in mail.outbox[-1].body
        challenge = self._password_step(client, cafe).json()["challenge"]
        again = post(client, cafe.tenant, LOGIN_2FA, {"challenge": challenge, "code": codes[0]})
        assert again.status_code == 400

    def test_secret_is_stored_encrypted(self, cafe):
        stored = TwoFactorDevice.objects.get(user=cafe.user).secret_encrypted
        assert TEST_TOTP_SECRET not in stored

    def test_backup_codes_are_stored_hashed(self, cafe):
        codes = two_factor.new_backup_codes(cafe.user)
        stored = list(BackupCode.objects.values_list("code_hash", flat=True))
        assert not any(c.replace("-", "") in h for c in codes for h in stored)


class TestAdminsMustUseTwoFactor:
    def test_admin_without_two_factor_is_blocked_from_admin_features(self, client):
        owner = StaffMembershipFactory(role=Role.TENANT_OWNER, two_factor=False)
        access = login(client, owner.tenant, owner.user.email, TEST_PASSWORD).json()["access"]

        response = client.get(CUSTOMERS, HTTP_HOST=host(owner.tenant), **bearer(access))

        assert response.status_code == 403
        assert response.json()["detail"].startswith("Turn on two-factor")

    def test_me_tells_the_app_two_factor_is_required(self, client):
        owner = StaffMembershipFactory(two_factor=False)
        data = login(client, owner.tenant, owner.user.email, TEST_PASSWORD).json()
        assert data["two_factor"] == {"enabled": False, "required": True}

    def test_admins_cannot_turn_it_off(self, client):
        owner = StaffMembershipFactory()
        access = login(client, owner.tenant, owner.user.email, TEST_PASSWORD).json()["access"]
        response = post(
            client,
            owner.tenant,
            "/api/v1/accounts/2fa/disable",
            {"code": fresh_code(owner.user.email), "password": TEST_PASSWORD},
            access,
        )
        assert response.json()["code"] == "two_factor_required_for_role"


class TestSetup:
    def _signed_in(self, client, email="new@cafe.com.au"):
        membership = CafeMembershipFactory(user__email=email)
        access = login(client, membership.tenant, email, TEST_PASSWORD).json()["access"]
        return membership, access

    def test_full_setup_flow(self, client):
        membership, access = self._signed_in(client)
        setup = post(client, membership.tenant, "/api/v1/accounts/2fa/setup", access=access).json()
        assert setup["otpauth_uri"].startswith("otpauth://totp/Vendoloop%3Anew%40cafe.com.au?")

        code = two_factor.code_at(setup["secret"], two_factor.current_step())
        confirm = post(
            client, membership.tenant, "/api/v1/accounts/2fa/confirm", {"code": code}, access
        )

        assert len(confirm.json()["backup_codes"]) == 10
        assert two_factor.is_enabled(membership.user)
        assert "Two-factor sign-in was turned on" in mail.outbox[-1].body

    def test_setup_includes_a_qr_code_image_made_on_our_server(self, client):
        import base64

        membership, access = self._signed_in(client)
        setup = post(client, membership.tenant, "/api/v1/accounts/2fa/setup", access=access).json()
        prefix = "data:image/svg+xml;base64,"
        assert setup["qr_code"].startswith(prefix)
        svg = base64.b64decode(setup["qr_code"][len(prefix) :]).decode()
        assert "<svg" in svg and "<path" in svg
        assert "<script" not in svg
        assert setup["secret"] not in svg  # it's drawn as squares, not written as text

    def test_wrong_first_code_does_not_turn_it_on(self, client):
        membership, access = self._signed_in(client)
        post(client, membership.tenant, "/api/v1/accounts/2fa/setup", access=access)
        post(client, membership.tenant, "/api/v1/accounts/2fa/confirm", {"code": "000000"}, access)
        assert not two_factor.is_enabled(membership.user)

    def test_cafe_can_turn_it_off_with_password_and_code(self, client):
        membership, access = self._signed_in(client)
        give_two_factor(membership.user)

        wrong_password = post(
            client,
            membership.tenant,
            "/api/v1/accounts/2fa/disable",
            {"code": fresh_code("new@cafe.com.au"), "password": "nope-nope"},
            access,
        )
        ok = post(
            client,
            membership.tenant,
            "/api/v1/accounts/2fa/disable",
            {"code": fresh_code("new@cafe.com.au"), "password": TEST_PASSWORD},
            access,
        )

        assert wrong_password.status_code == 400
        assert ok.status_code == 204
        assert not two_factor.is_enabled(membership.user)
        assert "turned off" in mail.outbox[-1].body


class TestOtherSignInPaths:
    def test_google_sign_in_also_asks_for_the_code(self, client, monkeypatch, settings):
        from accounts import google_auth

        settings.GOOGLE_CLIENT_ID, settings.GOOGLE_CLIENT_SECRET = "cid", "secret"
        owner = StaffMembershipFactory(user__email="owner@gmail.com", user__google_sub="g-1")
        code = google_auth.make_handoff_code(owner.user.id, owner.tenant.id)

        response = post(client, owner.tenant, "/api/v1/accounts/google/complete", {"code": code})

        assert response.json()["two_factor_required"] is True


class TestSignedInDevices:
    def test_list_and_sign_out_another_device(self, client):
        membership = CafeMembershipFactory(user__email="sam@cafe.com.au")
        login(client, membership.tenant, "sam@cafe.com.au", TEST_PASSWORD)  # device A
        client.cookies.clear()
        access = login(client, membership.tenant, "sam@cafe.com.au", TEST_PASSWORD).json()["access"]

        listed = client.get(
            "/api/v1/accounts/sessions", HTTP_HOST=host(membership.tenant), **bearer(access)
        ).json()
        assert len(listed) == 2
        other = next(s for s in listed if not s["this_device"])

        post(
            client,
            membership.tenant,
            f"/api/v1/accounts/sessions/{other['id']}/revoke",
            access=access,
        )

        assert LoginSession.objects.get(pk=other["id"]).revoked_at is not None

    def test_sign_out_all_other_devices(self, client):
        membership = CafeMembershipFactory(user__email="sam@cafe.com.au")
        login(client, membership.tenant, "sam@cafe.com.au", TEST_PASSWORD)
        client.cookies.clear()
        access = login(client, membership.tenant, "sam@cafe.com.au", TEST_PASSWORD).json()["access"]

        post(client, membership.tenant, "/api/v1/accounts/sessions/revoke-others", access=access)

        assert LoginSession.objects.filter(revoked_at=None).count() == 1

    def test_cannot_touch_someone_elses_session(self, client):
        theirs = LoginSession.objects.create(user=UserFactory(), device_id_hash="x")
        membership = CafeMembershipFactory()
        access = login(client, membership.tenant, membership.user.email, TEST_PASSWORD).json()[
            "access"
        ]

        response = post(
            client,
            membership.tenant,
            f"/api/v1/accounts/sessions/{theirs.id}/revoke",
            access=access,
        )

        assert response.status_code == 404


class TestPlatformAdmin:
    def test_django_admin_needs_the_authenticator_code(self, client):
        staff = UserFactory(email="ops@vendoloop.com.au", is_staff=True, is_superuser=True)
        give_two_factor(staff)
        form = {"username": "ops@vendoloop.com.au", "password": TEST_PASSWORD}

        no_code = client.post("/django-admin/login/", {**form, "otp_code": "000000"})
        with_code = client.post(
            "/django-admin/login/", {**form, "otp_code": fresh_code("ops@vendoloop.com.au")}
        )

        assert no_code.status_code == 200  # form shown again with an error
        assert with_code.status_code == 302  # signed in

    def test_login_page_shows_the_code_box(self, client):
        """The real page must draw the field, not just accept it (this was missed once)."""
        page = client.get("/django-admin/login/").content.decode()
        assert 'name="otp_code"' in page
        assert 'autocomplete="one-time-code"' in page

    def test_staff_without_two_factor_cannot_use_django_admin(self, client):
        UserFactory(email="ops@vendoloop.com.au", is_staff=True)
        response = client.post(
            "/django-admin/login/",
            {"username": "ops@vendoloop.com.au", "password": TEST_PASSWORD, "otp_code": "123456"},
        )
        assert b"Set up two-factor" in response.content
