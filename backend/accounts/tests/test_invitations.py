import re
from datetime import timedelta

import pytest
from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from accounts.models import AuditEvent, Customer, Invitation, Membership, Role, User
from accounts.tests.factories import (
    TEST_PASSWORD,
    CafeMembershipFactory,
    StaffMembershipFactory,
    UserFactory,
)
from accounts.tests.helpers import APP, bearer, host, login
from tenants.tests.factories import PlanFactory, TenantFactory

CUSTOMERS = "/api/v1/accounts/customers"
STAFF = "/api/v1/accounts/staff"
INVITATIONS = "/api/v1/accounts/invitations"
LOOKUP = "/api/v1/accounts/invitations/lookup"
ACCEPT = "/api/v1/accounts/invitations/accept"

NEW_CAFE = {
    "business_name": "Harbour Espresso",
    "abn": "51824753556",
    "phone": "0412 345 678",
    "street": "5 Pier St",
    "suburb": "Pyrmont",
    "state": "NSW",
    "postcode": "2009",
    "contact_name": "Alex Chen",
    "contact_email": "Alex@HarbourEspresso.com.au",
}


@pytest.fixture
def tenant():
    return TenantFactory(
        name="Northside Provisions",
        plan=PlanFactory(limits={"customers": 5, "admin_users": 2}),
    )


@pytest.fixture
def owner(tenant):
    return StaffMembershipFactory(tenant=tenant, role=Role.TENANT_OWNER)


def access_for(client, tenant, membership):
    return login(client, tenant, membership.user.email, TEST_PASSWORD).json()["access"]


def post(client, tenant, url, data=None, access=None):
    extra = bearer(access) if access else {}
    return client.post(
        url, data or {}, content_type="application/json", HTTP_HOST=host(tenant), **APP, **extra
    )


def invite_token() -> str:
    return re.search(r"accept-invite#token=(\S+)", mail.outbox[-1].body).group(1)


class TestAddCustomer:
    def test_adds_an_approved_cafe_and_emails_an_invite(self, client, tenant, owner):
        access = access_for(client, tenant, owner)

        response = post(client, tenant, CUSTOMERS, NEW_CAFE, access)

        assert response.status_code == 201
        customer = Customer.objects.for_tenant(tenant).get()
        assert customer.status == Customer.Status.APPROVED
        assert customer.decided_by == owner.user
        invitation = Invitation.objects.get()
        assert invitation.email == "alex@harbourespresso.com.au"
        assert mail.outbox[-1].to == ["alex@harbourespresso.com.au"]
        assert "http://" + host(tenant) + ":5174/accept-invite#token=" in mail.outbox[-1].body

    def test_only_a_hash_of_the_token_is_stored(self, client, tenant, owner):
        post(client, tenant, CUSTOMERS, NEW_CAFE, access_for(client, tenant, owner))
        token = invite_token()
        assert Invitation.objects.get().token_hash != token
        assert token not in str(Invitation.objects.values().get())

    def test_counts_against_the_customer_limit(self, client, owner):
        tenant = owner.tenant
        tenant.plan.limits = {"customers": 0, "admin_users": 2}
        tenant.plan.save()
        response = post(client, tenant, CUSTOMERS, NEW_CAFE, access_for(client, tenant, owner))
        assert response.json()["code"] == "plan_limit_reached"
        assert not Customer.objects.exists()

    def test_cafe_users_cannot_add_cafes(self, client, tenant):
        cafe = CafeMembershipFactory(customer__tenant=tenant)
        response = post(client, tenant, CUSTOMERS, NEW_CAFE, access_for(client, tenant, cafe))
        assert response.status_code == 403


class TestAccept:
    def _invite(self, client, tenant, owner):
        post(client, tenant, CUSTOMERS, NEW_CAFE, access_for(client, tenant, owner))
        client.cookies.clear()
        return invite_token()

    def test_lookup_shows_who_it_is_for(self, client, tenant, owner):
        token = self._invite(client, tenant, owner)
        data = post(client, tenant, LOOKUP, {"token": token}).json()
        assert data["email"] == "alex@harbourespresso.com.au"
        assert data["business_name"] == "Harbour Espresso"
        assert data["has_login"] is False

    def test_new_person_sets_a_password_and_is_signed_in(self, client, tenant, owner):
        token = self._invite(client, tenant, owner)

        response = post(client, tenant, ACCEPT, {"token": token, "password": "Harbour-coffee-42"})

        assert response.status_code == 200
        assert response.json()["access"]
        assert response.json()["membership"]["customer"]["can_order"] is True
        user = User.objects.get(email="alex@harbourespresso.com.au")
        assert user.email_verified and user.full_name == "Alex Chen"
        assert AuditEvent.objects.filter(action="invitation.accepted").exists()

    def test_weak_password_is_refused(self, client, tenant, owner):
        token = self._invite(client, tenant, owner)
        response = post(client, tenant, ACCEPT, {"token": token, "password": "short"})
        assert response.status_code == 400 and "password" in response.json()
        assert not Membership.objects.filter(role=Role.CUSTOMER_USER).exists()

    def test_link_works_only_once(self, client, tenant, owner):
        token = self._invite(client, tenant, owner)
        post(client, tenant, ACCEPT, {"token": token, "password": "Harbour-coffee-42"})
        again = post(client, tenant, ACCEPT, {"token": token, "password": "Harbour-coffee-42"})
        assert again.json()["code"] == "invitation_invalid"

    def test_expired_link_is_refused(self, client, tenant, owner):
        token = self._invite(client, tenant, owner)
        Invitation.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        response = post(client, tenant, ACCEPT, {"token": token, "password": "Harbour-coffee-42"})
        assert response.json()["code"] == "invitation_invalid"

    def test_link_only_works_on_its_own_wholesalers_site(self, client, tenant, owner):
        token = self._invite(client, tenant, owner)
        other = TenantFactory()
        response = post(client, other, ACCEPT, {"token": token, "password": "Harbour-coffee-42"})
        assert response.json()["code"] == "invitation_invalid"

    def test_existing_login_needs_its_password_or_a_sign_in(self, client, tenant, owner):
        UserFactory(email="alex@harbourespresso.com.au")
        token = self._invite(client, tenant, owner)

        no_proof = post(client, tenant, ACCEPT, {"token": token})
        wrong = post(client, tenant, ACCEPT, {"token": token, "password": "a-guess-at-it"})
        right = post(client, tenant, ACCEPT, {"token": token, "password": TEST_PASSWORD})

        assert no_proof.json()["code"] == wrong.json()["code"] == "needs_sign_in"
        assert right.status_code == 200

    def test_existing_login_signed_in_can_accept_without_password(self, client, tenant, owner):
        user = UserFactory(email="alex@harbourespresso.com.au")
        CafeMembershipFactory(user=user)  # orders from another wholesaler
        token = self._invite(client, tenant, owner)
        access = login(client, tenant, user.email, TEST_PASSWORD).json()["access"]

        response = post(client, tenant, ACCEPT, {"token": token}, access)

        assert response.status_code == 200
        assert user.memberships.count() == 2

    def test_unconfirmed_squatter_loses_the_email_to_the_invitee(self, client, tenant, owner):
        squatter = UserFactory(email="alex@harbourespresso.com.au", email_verified_at=None)
        version = squatter.token_version
        token = self._invite(client, tenant, owner)

        post(client, tenant, ACCEPT, {"token": token, "password": "Harbour-coffee-42"})

        squatter.refresh_from_db()
        assert squatter.check_password("Harbour-coffee-42")
        assert not squatter.check_password(TEST_PASSWORD)
        assert squatter.token_version == version + 1


class TestStaffInvites:
    def test_owner_invites_staff(self, client, tenant, owner):
        response = post(
            client,
            tenant,
            STAFF,
            {"email": "pat@northside.com.au", "full_name": "Pat"},
            access_for(client, tenant, owner),
        )
        assert response.status_code == 201
        assert "join the Northside Provisions team" in mail.outbox[-1].body

        client.cookies.clear()
        post(
            client, tenant, ACCEPT, {"token": invite_token(), "password": "Violet-kettle-sunrise-8"}
        )
        member = Membership.objects.get(user__email="pat@northside.com.au")
        assert member.role == Role.TENANT_STAFF and member.customer is None

    def test_staff_cannot_invite_staff(self, client, tenant):
        staff = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF)
        response = post(
            client,
            tenant,
            STAFF,
            {"email": "x@y.com", "full_name": "X"},
            access_for(client, tenant, staff),
        )
        assert response.status_code == 403

    def test_admin_users_limit_counts_members_and_open_invites(self, client, tenant, owner):
        access = access_for(client, tenant, owner)  # owner is seat 1 of 2
        first = post(client, tenant, STAFF, {"email": "a@n.com", "full_name": "A"}, access)
        second = post(client, tenant, STAFF, {"email": "b@n.com", "full_name": "B"}, access)

        assert first.status_code == 201
        assert second.json()["code"] == "plan_limit_reached"

    def test_cannot_invite_an_existing_member(self, client, tenant, owner):
        response = post(
            client,
            tenant,
            STAFF,
            {"email": owner.user.email, "full_name": "Me"},
            access_for(client, tenant, owner),
        )
        assert response.json()["code"] == "already_member"


class TestManageInvites:
    def test_list_resend_and_revoke(self, client, tenant, owner):
        access = access_for(client, tenant, owner)
        post(client, tenant, CUSTOMERS, NEW_CAFE, access)
        old_token = invite_token()
        invitation = Invitation.objects.get()

        listed = client.get(INVITATIONS, HTTP_HOST=host(tenant), **bearer(access)).json()
        assert [i["id"] for i in listed] == [invitation.id]

        post(client, tenant, f"{INVITATIONS}/{invitation.id}/resend", access=access)
        new_token = invite_token()
        assert new_token != old_token
        assert post(client, tenant, LOOKUP, {"token": old_token}).status_code == 400  # old dead

        post(client, tenant, f"{INVITATIONS}/{invitation.id}/revoke", access=access)
        assert post(client, tenant, LOOKUP, {"token": new_token}).status_code == 400

    def test_cannot_touch_another_wholesalers_invitations(self, client, tenant, owner):
        other_owner = StaffMembershipFactory(role=Role.TENANT_OWNER)
        post(
            client,
            other_owner.tenant,
            CUSTOMERS,
            NEW_CAFE,
            access_for(client, other_owner.tenant, other_owner),
        )
        theirs = Invitation.objects.get()

        access = access_for(client, tenant, owner)
        response = post(client, tenant, f"{INVITATIONS}/{theirs.id}/revoke", access=access)

        assert response.status_code == 404
        theirs.refresh_from_db()
        assert theirs.revoked_at is None


def test_create_tenant_prints_an_owner_invitation(capsys, db):
    call_command("create_tenant", "acme", "Acme Bakery", "--owner-email", "Owner@Acme.com.au")
    out = capsys.readouterr().out
    assert "http://acme.localhost:5174/accept-invite#token=" in out
    invitation = Invitation.objects.get()
    assert invitation.role == Role.TENANT_OWNER and invitation.email == "owner@acme.com.au"
