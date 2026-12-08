import pytest
from django.http import Http404

from tenants.middleware import tenant_slug_from_host
from tenants.tests.factories import TenantFactory


def test_slug_is_read_from_the_subdomain():
    assert tenant_slug_from_host("acme.vendoloop.com.au", "vendoloop.com.au") == "acme"
    assert tenant_slug_from_host("ACME.localhost:5174", "localhost") == "acme"


def test_platform_domain_and_other_hosts_have_no_tenant():
    assert tenant_slug_from_host("vendoloop.com.au", "vendoloop.com.au") is None
    assert tenant_slug_from_host("localhost:8001", "localhost") is None
    assert tenant_slug_from_host("127.0.0.1", "localhost") is None


def test_www_is_the_platform_site():
    assert tenant_slug_from_host("www.vendoloop.com.au", "vendoloop.com.au") is None
    assert tenant_slug_from_host("WWW.localhost:5174", "localhost") is None


def test_nested_subdomains_are_rejected():
    with pytest.raises(Http404):
        tenant_slug_from_host("a.b.vendoloop.com.au", "vendoloop.com.au")


@pytest.mark.django_db
def test_unknown_subdomain_returns_404(client):
    response = client.get("/api/v1/health", HTTP_HOST="nobody.localhost")
    assert response.status_code == 404


@pytest.mark.django_db
def test_inactive_wholesaler_returns_404(client):
    TenantFactory(slug="closed", is_active=False)
    response = client.get("/api/v1/health", HTTP_HOST="closed.localhost")
    assert response.status_code == 404


@pytest.mark.django_db
def test_root_domain_still_serves_the_api(client):
    assert client.get("/api/v1/health", HTTP_HOST="localhost").status_code == 200
