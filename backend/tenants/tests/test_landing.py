"""The public landing page: who can edit it, what's accepted, and what anyone can read."""

import pytest

from accounts.models import AuditEvent, Role
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

LANDING = "/api/v1/tenant-settings/landing"
CONFIG = "/api/v1/tenant-config"


@pytest.fixture
def tenant():
    return TenantFactory()


def owner(client, tenant):
    return staff_api(client, tenant, role=Role.TENANT_OWNER)


def test_owner_edits_and_it_shows_publicly(client, tenant):
    api = owner(client, tenant)
    r = api.patch(
        LANDING,
        {
            "landing_headline": "  Fresh before you open  ",
            "landing_intro": "Overnight bakery runs.",
            "landing_delivery_areas": [
                {"area": " Inner West ", "days": "Mon - Sat"},
                {"area": "", "days": ""},  # an empty row from the form is dropped
            ],
            "landing_phone": "02 9123 4567",
            "landing_email": "orders@example.com",
        },
    )
    assert r.status_code == 200, r.json()
    assert r.json()["landing_headline"] == "Fresh before you open"
    assert r.json()["landing_delivery_areas"] == [{"area": "Inner West", "days": "Mon - Sat"}]
    assert AuditEvent.objects.filter(action="tenant.landing.updated", tenant=tenant).exists()

    client.logout()
    public = client.get(CONFIG, HTTP_HOST=f"{tenant.slug}.localhost").json()
    assert public["landing"]["headline"] == "Fresh before you open"
    assert public["landing"]["phone"] == "02 9123 4567"
    assert public["default_cutoff"] == {"days_before": 1, "time": "14:00"}


def test_staff_can_read_but_not_change(client, tenant):
    api = staff_api(client, tenant)
    assert api.get(LANDING).status_code == 200
    assert api.patch(LANDING, {"landing_headline": "Mine"}).status_code == 403


def test_customers_cannot_read_or_change(client, tenant):
    api = cafe_api(client, tenant)
    assert api.get(LANDING).status_code == 403
    assert api.patch(LANDING, {"landing_headline": "Mine"}).status_code == 403


def test_signed_out_cannot_change(client, tenant):
    r = client.patch(
        LANDING,
        {"landing_headline": "x"},
        content_type="application/json",
        HTTP_HOST=f"{tenant.slug}.localhost",
    )
    assert r.status_code == 401


def test_only_changes_this_wholesaler(client, tenant):
    other = TenantFactory(landing_headline="Theirs")
    owner(client, tenant).patch(LANDING, {"landing_headline": "Ours"})
    other.refresh_from_db()
    assert other.landing_headline == "Theirs"
    theirs = client.get(CONFIG, HTTP_HOST=f"{other.slug}.localhost").json()
    assert theirs["landing"]["headline"] == "Theirs"


@pytest.mark.parametrize(
    "areas",
    [
        "Inner West",
        [{"area": "Inner West"}],
        [{"area": "Inner West", "days": "Mon", "html": "<b>x</b>"}],
        [{"area": "", "days": "Mon"}],
        [{"area": "x" * 81, "days": "Mon"}],
        [{"area": 5, "days": "Mon"}],
        [{"area": f"Area {i}", "days": "Mon"} for i in range(21)],
    ],
)
def test_bad_delivery_areas_are_refused(client, tenant, areas):
    r = owner(client, tenant).patch(LANDING, {"landing_delivery_areas": areas})
    assert r.status_code == 400
    assert "landing_delivery_areas" in r.json()


@pytest.mark.parametrize(
    "field, value",
    [
        ("landing_phone", "call me"),
        ("landing_email", "not-an-email"),
        ("landing_headline", "x" * 101),
    ],
)
def test_bad_text_is_refused(client, tenant, field, value):
    r = owner(client, tenant).patch(LANDING, {field: value})
    assert r.status_code == 400
    assert field in r.json()


ABOUT = {
    "type": "doc",
    "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": "Family bakers since 2014."}]},
        {
            "type": "bulletList",
            "content": [
                {
                    "type": "listItem",
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [
                                {"type": "text", "text": "Organic", "marks": [{"type": "bold"}]}
                            ],
                        }
                    ],
                }
            ],
        },
    ],
}


def test_about_is_formatted_text_and_public(client, tenant):
    r = owner(client, tenant).patch(LANDING, {"landing_about": ABOUT})
    assert r.status_code == 200, r.json()
    client.logout()
    config = client.get("/api/v1/tenant-config", HTTP_HOST=f"{tenant.slug}.localhost").json()
    assert config["landing"]["about"] == ABOUT


@pytest.mark.parametrize(
    "about",
    [
        "Plain text is not accepted any more",
        {
            "type": "doc",
            "content": [{"type": "heading", "attrs": {"level": 2}, "content": []}],
        },
        {
            "type": "doc",
            "content": [
                {
                    "type": "paragraph",
                    "content": [
                        {
                            "type": "text",
                            "text": "x",
                            "marks": [{"type": "link", "attrs": {"href": "data:text/html,hi"}}],
                        }
                    ],
                }
            ],
        },
    ],
)
def test_bad_about_is_refused(client, tenant, about):
    r = owner(client, tenant).patch(LANDING, {"landing_about": about})
    assert r.status_code == 400 and "landing_about" in r.json()
