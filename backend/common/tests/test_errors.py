from rest_framework.exceptions import NotFound

from common.errors import DomainError, PlanLimitReached, api_exception_handler


def test_plan_limit_becomes_a_403_with_a_clear_message():
    response = api_exception_handler(PlanLimitReached(), {})

    assert response.status_code == 403
    assert response.data["code"] == "plan_limit_reached"
    assert "Upgrade" in response.data["detail"]


def test_domain_error_uses_a_custom_message():
    response = api_exception_handler(DomainError("Cutoff has passed."), {})

    assert response.status_code == 400
    assert response.data["detail"] == "Cutoff has passed."


def test_other_errors_fall_back_to_drf():
    response = api_exception_handler(NotFound(), {})

    assert response.status_code == 404


def test_framework_errors_carry_a_code_too(client):
    """The app reacts to codes (e.g. "two_factor_setup_required"), never to message text."""
    response = client.get("/api/v1/accounts/me", HTTP_HOST="localhost")
    assert response.status_code == 401
    assert response.json()["code"] == "not_authenticated"
