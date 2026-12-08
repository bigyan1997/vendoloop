import pytest

from tenants.tests.factories import TenantFactory


@pytest.mark.django_db
def test_returns_branding_and_features_for_the_host(client):
    TenantFactory(
        slug="northside",
        name="Northside Provisions",
        brand_color="#2F6B3A",
        logo_url="https://example.com/logo.png",
    )

    response = client.get("/api/v1/tenant-config", HTTP_HOST="northside.localhost")

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Northside Provisions"
    assert data["brand_color"] == "#2F6B3A"
    assert data["logo_url"] == "https://example.com/logo.png"
    assert data["features"]["xero"] is True


@pytest.mark.django_db
def test_never_returns_another_wholesalers_config(client):
    TenantFactory(slug="alpha", name="Alpha Foods")
    TenantFactory(slug="beta", name="Beta Bakery")

    response = client.get("/api/v1/tenant-config", HTTP_HOST="beta.localhost")

    assert response.json()["name"] == "Beta Bakery"


@pytest.mark.django_db
def test_empty_branding_comes_back_as_null(client):
    TenantFactory(slug="plain")

    data = client.get("/api/v1/tenant-config", HTTP_HOST="plain.localhost").json()

    assert data["logo_url"] is None
    assert data["brand_color"] is None


@pytest.mark.django_db
def test_root_domain_has_no_tenant_config(client):
    response = client.get("/api/v1/tenant-config", HTTP_HOST="localhost")
    assert response.status_code == 404
    # The frontend shows Vendoloop's own site only for this code...
    assert response.json()["code"] == "platform_site"


@pytest.mark.django_db
def test_unknown_wholesaler_address_is_not_the_platform_site(client):
    # ...and "no wholesaler here" for a mistyped address.
    response = client.get("/api/v1/tenant-config", HTTP_HOST="nobody.localhost")
    assert response.status_code == 404
    assert b"platform_site" not in response.content
