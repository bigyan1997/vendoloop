import pytest


@pytest.mark.django_db
def test_api_routes_are_only_served_under_a_version(client):
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/api/health").status_code == 404
