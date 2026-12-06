from django.conf import settings

APP = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def host(tenant) -> str:
    return f"{tenant.slug}.localhost"


def login(client, tenant, email, password, **extra):
    return client.post(
        "/api/v1/accounts/login",
        {"email": email, "password": password, "turnstile_token": "ok"},
        content_type="application/json",
        HTTP_HOST=host(tenant) if tenant else "localhost",
        **APP,
        **extra,
    )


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
