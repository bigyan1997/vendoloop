import pytest
from django.core import mail

from marketing.models import WaitlistEntry
from tenants.tests.factories import TenantFactory

URL = "/api/v1/marketing/waitlist"
ROOT = {"HTTP_HOST": "localhost", "HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def form(**overrides):
    data = {
        "business_name": "Harbour Bakehouse",
        "contact_name": "Sam Lee",
        "email": "Sam@Harbour.test",
        "phone": "02 9555 0101",
        "sells": "bakery",
        "customers": "30_150",
        "plan": "growth",
        "wants_demo": True,
        "message": "We deliver to 80 cafés & restaurants.",
        "turnstile_token": "ok",
    }
    data.update(overrides)
    return data


def post(client, data, **extra):
    return client.post(URL, data, content_type="application/json", **{**ROOT, **extra})


@pytest.fixture(autouse=True)
def _team_email(settings):
    settings.WAITLIST_NOTIFY_EMAIL = "team@vendoloop.test"


@pytest.mark.django_db
def test_joining_saves_the_entry_and_sends_both_emails(client):
    response = post(client, form())

    assert response.status_code == 202
    entry = WaitlistEntry.objects.get()
    assert entry.email == "sam@harbour.test"  # stored lower case
    assert entry.business_name == "Harbour Bakehouse"
    assert entry.plan == "growth" and entry.wants_demo is True
    assert entry.status == "new"

    thanks, alert = mail.outbox
    assert thanks.to == ["sam@harbour.test"]
    assert "Sam Lee" in thanks.body and "walkthrough" in thanks.body
    assert alert.to == ["team@vendoloop.test"]
    assert alert.subject == "New waitlist entry: Harbour Bakehouse"
    # Plain text: "&" stays "&", not "&amp;".
    assert "80 cafés & restaurants" in alert.body


@pytest.mark.django_db
def test_no_team_alert_when_no_address_is_set(client, settings):
    settings.WAITLIST_NOTIFY_EMAIL = ""
    post(client, form())
    assert [m.to for m in mail.outbox] == [["sam@harbour.test"]]


@pytest.mark.django_db
def test_asking_again_updates_the_entry_instead_of_duplicating(client):
    post(client, form())
    response = post(client, form(email="sam@harbour.test", business_name="Harbour Bakery Co"))

    assert response.status_code == 202
    entry = WaitlistEntry.objects.get()
    assert entry.business_name == "Harbour Bakery Co"
    assert entry.times_submitted == 2


@pytest.mark.django_db
def test_same_answer_for_new_and_existing_emails(client):
    first = post(client, form()).json()
    again = post(client, form()).json()
    assert first == again


@pytest.mark.django_db
def test_plan_and_demo_are_optional(client):
    data = form()
    for key in ("plan", "wants_demo", "message", "phone"):
        data.pop(key)
    assert post(client, data).status_code == 202
    entry = WaitlistEntry.objects.get()
    assert entry.plan == "not_sure" and entry.wants_demo is False


@pytest.mark.django_db
@pytest.mark.parametrize(
    "field,value",
    [
        ("business_name", ""),
        ("contact_name", ""),
        ("email", "not-an-email"),
        ("sells", "weapons"),
        ("customers", "lots"),
        ("plan", "free-forever"),
        ("phone", "call me"),
        ("business_name", "x" * 151),
        ("message", "x" * 1001),
        # A line break in a name could add a header to the alert email.
        ("business_name", "Harbour\nBcc: everyone@example.com"),
        ("contact_name", "Sam\r\nLee"),
    ],
)
def test_bad_answers_are_refused(client, field, value):
    response = post(client, form(**{field: value}))
    assert response.status_code == 400
    assert field in response.json()
    assert not WaitlistEntry.objects.exists()
    assert not mail.outbox


@pytest.mark.django_db
def test_bot_check_is_required(client):
    assert post(client, form(turnstile_token="")).status_code == 400
    assert post(client, form(turnstile_token="fail")).status_code == 400
    assert not WaitlistEntry.objects.exists()


@pytest.mark.django_db
def test_honeypot_is_quietly_dropped(client):
    response = post(client, form(website="http://spam.example"))
    assert response.status_code == 202  # looks like it worked, so the bot moves on
    assert not WaitlistEntry.objects.exists()
    assert not mail.outbox


@pytest.mark.django_db
def test_needs_the_app_header(client):
    response = client.post(URL, form(), content_type="application/json", HTTP_HOST="localhost")
    assert response.status_code == 403
    assert not WaitlistEntry.objects.exists()


@pytest.mark.django_db
def test_only_on_vendoloops_own_site(client):
    TenantFactory(slug="northside")
    response = post(client, form(), HTTP_HOST="northside.localhost")
    assert response.status_code == 404
    assert not WaitlistEntry.objects.exists()


@pytest.mark.django_db
def test_works_on_www_too(client):
    assert post(client, form(), HTTP_HOST="www.localhost").status_code == 202


@pytest.mark.django_db
def test_only_post_is_allowed(client):
    post(client, form())
    # Nobody can read the list through the API.
    assert client.get(URL, **ROOT).status_code == 405


@pytest.mark.django_db
def test_rate_limited_per_email(client):
    for _ in range(3):
        assert post(client, form()).status_code == 202
    assert post(client, form()).status_code == 429


@pytest.mark.django_db
def test_rate_limited_per_ip(client):
    for i in range(10):
        assert post(client, form(email=f"person{i}@example.com")).status_code == 202
    assert post(client, form(email="another@example.com")).status_code == 429


@pytest.mark.django_db
def test_entries_are_in_django_admin_and_it_needs_a_login(client):
    # Signing in there needs two-factor (tested in accounts/tests/test_two_factor.py).
    from django.contrib import admin

    assert admin.site.is_registered(WaitlistEntry)
    post(client, form())
    page = client.get("/django-admin/marketing/waitlistentry/", HTTP_HOST="localhost")
    assert page.status_code == 302
    assert page.url.startswith("/django-admin/login/")
