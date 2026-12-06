from django.conf import settings

APP = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def host(tenant) -> str:
    return f"{tenant.slug}.localhost"


def login(client, tenant, email, password, *, auto_two_factor=True, **extra):
    """Sign in like the app would. If two-factor is on, also answers the code step
    (unless auto_two_factor=False, to test that step itself)."""
    http_host = host(tenant) if tenant else "localhost"
    response = client.post(
        "/api/v1/accounts/login",
        {"email": email, "password": password, "turnstile_token": "ok"},
        content_type="application/json",
        HTTP_HOST=http_host,
        **APP,
        **extra,
    )
    if (
        auto_two_factor
        and response.status_code == 200
        and response.json().get("two_factor_required")
    ):
        response = client.post(
            "/api/v1/accounts/login/2fa",
            {"challenge": response.json()["challenge"], "code": fresh_code(email)},
            content_type="application/json",
            HTTP_HOST=http_host,
            **APP,
            **extra,
        )
    return response


def fresh_code(email: str) -> str:
    """A valid app code for this test user that hasn't been used yet."""
    from accounts import two_factor
    from accounts.models import TwoFactorDevice
    from accounts.tests.factories import TEST_TOTP_SECRET

    step = two_factor.current_step()
    # Test-only: allow the current code again, so one test can sign in several times.
    TwoFactorDevice.objects.filter(user__email=email.lower()).update(last_step=step - 2)
    return two_factor.code_at(TEST_TOTP_SECRET, step)


def refresh(client, tenant, **extra):
    return client.post(
        "/api/v1/accounts/token/refresh",
        HTTP_HOST=host(tenant) if tenant else "localhost",
        **{**APP, **extra},
    )


def refresh_cookie(response) -> str:
    return response.cookies[settings.REFRESH_COOKIE["name"]].value


def bearer(access: str) -> dict:
    return {"HTTP_AUTHORIZATION": f"Bearer {access}"}
