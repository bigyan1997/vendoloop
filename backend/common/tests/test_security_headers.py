"""Every response carries the security headers; the API also refuses to be cached."""

import pytest

from common.security_headers import API_CSP, HTML_CSP

pytestmark = pytest.mark.django_db


def test_api_responses_get_the_strict_headers(client):
    response = client.get("/api/v1/health")
    assert response["Content-Security-Policy"] == API_CSP
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Referrer-Policy"] == "same-origin"
    assert response["Cross-Origin-Opener-Policy"] == "same-origin"
    assert response["Cross-Origin-Resource-Policy"] == "same-origin"
    assert "camera=()" in response["Permissions-Policy"]
    assert response["Cache-Control"] == "no-store"


def test_api_errors_get_them_too(client):
    response = client.get("/api/v1/no-such-endpoint")
    assert response.status_code == 404
    assert response["Content-Security-Policy"] in (API_CSP, HTML_CSP)
    assert response["Cache-Control"] == "no-store"


def test_django_admin_pages_get_the_html_policy(client):
    response = client.get("/django-admin/login/")
    assert response["Content-Security-Policy"] == HTML_CSP
    assert "frame-ancestors 'none'" in HTML_CSP
    assert "unsafe-eval" not in HTML_CSP
    assert "script-src 'self'" in HTML_CSP
