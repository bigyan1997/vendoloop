"""Turning a waitlist entry into a wholesaler from the Django admin ("Set up account")."""

import re

import pytest
from django.core import mail

from accounts.models import AuditEvent, Invitation, Role
from accounts.tests.factories import TEST_PASSWORD, UserFactory, give_two_factor
from accounts.tests.helpers import fresh_code
from marketing.admin import suggested_name, suggested_slug
from marketing.models import WaitlistEntry
from tenants.models import Tenant
from tenants.tests.factories import TenantFactory

ADMIN = "/django-admin/marketing/waitlistentry"


@pytest.fixture
def entry(db):
    return WaitlistEntry.objects.create(
        business_name="Harbour Bakehouse Pty Ltd",
        contact_name="Sam Lee",
        email="sam@harbour.test",
        sells="bakery",
        customers="30_150",
    )


def sign_in(client, *, superuser=True):
    email = "ops@vendoloop.com.au"
    staff = UserFactory(email=email, is_staff=True, is_superuser=superuser)
    give_two_factor(staff)
    response = client.post(
        "/django-admin/login/",
        {"username": email, "password": TEST_PASSWORD, "otp_code": fresh_code(email)},
    )
    assert response.status_code == 302
    return staff


def set_up(client, entry, **form):
    data = {"name": "Harbour Bakehouse", "slug": "harbour", **form}
    return client.post(f"{ADMIN}/{entry.pk}/set-up-account/", data)


def test_suggested_name_drops_the_legal_ending():
    assert suggested_name("Harbour Bakehouse Pty Ltd") == "Harbour Bakehouse"
    assert suggested_name("Harbour Bakehouse PTY. LTD.") == "Harbour Bakehouse"
    assert suggested_name("Acme Foods, Limited") == "Acme Foods"
    assert suggested_name("Ltd Edition Coffee") == "Ltd Edition Coffee"  # only at the end


def test_suggested_address():
    assert suggested_slug("Harbour Bakehouse Pty Ltd") == "harbour-bakehouse"
    assert suggested_slug("Café Crème & Co.") == "cafe-creme-co"
    assert len(suggested_slug("x" * 200)) == 63


@pytest.mark.django_db
class TestSetUpAccount:
    def test_creates_the_wholesaler_invites_the_owner_and_marks_the_entry(self, client, entry):
        staff = sign_in(client)

        response = set_up(client, entry)

        assert response.status_code == 302
        tenant = Tenant.objects.get(slug="harbour")
        assert tenant.name == "Harbour Bakehouse"
        assert tenant.plan.code == "growth"  # the trial plan
        entry.refresh_from_db()
        assert entry.tenant == tenant
        assert entry.status == WaitlistEntry.Status.SET_UP

        invite = Invitation.objects.get(tenant=tenant)
        assert invite.email == "sam@harbour.test"
        assert invite.role == Role.TENANT_OWNER
        assert invite.full_name == "Sam Lee"

        (email,) = mail.outbox
        assert email.to == ["sam@harbour.test"]
        assert email.subject == "Your Vendoloop account for Harbour Bakehouse is ready"
        link = re.search(r"https?://\S+/accept-invite#token=\S+", email.body)
        assert link and link.group().startswith("http://harbour.localhost")
        assert "two-factor" in email.body

        event = AuditEvent.objects.get(action="waitlist.account_set_up")
        assert event.actor == staff and event.tenant == tenant

    def test_success_message_and_no_second_button(self, client, entry):
        sign_in(client)
        page = client.get(f"{ADMIN}/{entry.pk}/change/").content.decode()
        assert "set-up-account/" in page

        set_up(client, entry)
        page = client.get(f"{ADMIN}/{entry.pk}/change/").content.decode()
        assert "is set up at http://harbour.localhost:5174/" in page
        assert "set-up-account/" not in page

    def test_the_form_suggests_name_and_address(self, client, entry):
        sign_in(client)
        page = client.get(f"{ADMIN}/{entry.pk}/set-up-account/").content.decode()
        assert 'value="Harbour Bakehouse"' in page
        assert 'value="harbour-bakehouse"' in page
        assert "sam@harbour.test" in page

    @pytest.mark.parametrize(
        "slug,message",
        [
            ("Bad Address!", "Use lowercase letters"),
            ("www", "reserved"),
            ("-harbour", "Use lowercase letters"),
        ],
    )
    def test_bad_addresses_create_nothing(self, client, entry, slug, message):
        sign_in(client)
        response = set_up(client, entry, slug=slug)
        assert response.status_code == 200  # the form again, with the error
        assert message in response.content.decode()
        assert not Tenant.objects.filter(name="Harbour Bakehouse").exists()
        assert not Invitation.objects.exists()
        assert not mail.outbox
        entry.refresh_from_db()
        assert entry.tenant is None and entry.status == WaitlistEntry.Status.NEW

    def test_an_address_already_taken_creates_nothing(self, client, entry):
        TenantFactory(slug="harbour", name="Someone Else")
        sign_in(client)
        response = set_up(client, entry)
        assert response.status_code == 200
        assert "already exists" in response.content.decode()
        assert Tenant.objects.filter(slug="harbour").count() == 1
        assert not mail.outbox

    def test_cannot_set_up_twice(self, client, entry):
        sign_in(client)
        set_up(client, entry)
        mail.outbox.clear()

        response = set_up(client, entry, slug="harbour-two")

        assert response.status_code == 302
        assert not Tenant.objects.filter(slug="harbour-two").exists()
        assert not mail.outbox

    def test_list_action_opens_the_form_for_one_entry(self, client, entry):
        sign_in(client)
        response = client.post(
            f"{ADMIN}/", {"action": "set_up_account_action", "_selected_action": [entry.pk]}
        )
        assert response.status_code == 302
        assert response.url == f"{ADMIN}/{entry.pk}/set-up-account/"

    def test_list_action_refuses_several_entries(self, client, entry):
        other = WaitlistEntry.objects.create(
            business_name="B",
            contact_name="B",
            email="b@b.test",
            sells="other",
            customers="not_sure",
        )
        sign_in(client)
        response = client.post(
            f"{ADMIN}/",
            {"action": "set_up_account_action", "_selected_action": [entry.pk, other.pk]},
            follow=True,
        )
        assert "Tick exactly one entry" in response.content.decode()
        assert not Tenant.objects.exists()

    def test_staff_without_the_permission_are_refused(self, client, entry):
        staff = sign_in(client, superuser=False)
        from django.contrib.auth.models import Permission

        staff.user_permissions.add(Permission.objects.get(codename="change_waitlistentry"))
        response = set_up(client, entry)
        assert response.status_code == 403
        assert not Tenant.objects.exists()

    def test_signed_out_people_are_sent_to_the_login_page(self, client, entry):
        response = set_up(client, entry)
        assert response.status_code == 302
        assert response.url.startswith("/django-admin/login/")
        assert not Tenant.objects.exists()


@pytest.mark.django_db
def test_create_tenant_command_still_prints_the_link_without_emailing(capsys):
    from django.core.management import call_command

    call_command("create_tenant", "acme", "Acme", "--owner-email", "o@acme.test")
    assert "accept-invite#token=" in capsys.readouterr().out
    assert not mail.outbox
