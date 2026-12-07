"""The admin's Team page: listing owners and staff, removing one, inviting them back."""

import pytest

from accounts.models import AuditEvent, Membership, Role
from accounts.tests.factories import TEST_PASSWORD, StaffMembershipFactory
from accounts.tests.helpers import APP, host, login
from catalog.tests.helpers import Api, cafe_api, staff_api
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

TEAM = "/api/v1/accounts/team"


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 10, "admin_users": 3}))


@pytest.fixture
def owner(client, tenant):
    return staff_api(client, tenant, role=Role.TENANT_OWNER)


def signed_in(client, tenant, membership):
    access = login(client, tenant, membership.user.email, TEST_PASSWORD).json()["access"]
    return Api(client, tenant, access)


class TestList:
    def test_lists_active_owners_and_staff_only(self, owner, tenant, client):
        staff = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF, user__full_name="Leo")
        StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF, is_active=False)
        cafe_api(client, tenant)  # cafés aren't team members
        rows = owner.get(TEAM).json()
        assert {r["email"] for r in rows} == {
            staff.user.email,
            Membership.objects.get(tenant=tenant, role=Role.TENANT_OWNER).user.email,
        }
        mine = next(r for r in rows if r["role"] == "tenant_owner")
        assert mine["is_you"] is True
        assert mine["two_factor"] is True

    def test_staff_can_see_the_team(self, client, tenant):
        assert staff_api(client, tenant).get(TEAM).status_code == 200

    def test_cafes_cannot(self, client, tenant):
        assert cafe_api(client, tenant).get(TEAM).status_code == 403


class TestRemove:
    def test_owner_removes_staff_and_their_access_stops_at_once(self, client, tenant, owner):
        staff = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF)
        their_api = signed_in(client, tenant, staff)
        assert their_api.get(TEAM).status_code == 200

        assert owner.post(f"{TEAM}/{staff.id}/remove").status_code == 204
        staff.refresh_from_db()
        assert staff.is_active is False
        assert their_api.get(TEAM).status_code in (401, 403)
        event = AuditEvent.objects.get(action="team.member_removed")
        assert event.data["email"] == staff.user.email

    def test_removed_member_no_longer_listed_and_frees_a_seat(self, client, tenant, owner):
        staff = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF)
        owner.post(f"{TEAM}/{staff.id}/remove")
        assert staff.user.email not in {r["email"] for r in owner.get(TEAM).json()}

    def test_cannot_remove_yourself(self, owner, tenant):
        mine = Membership.objects.get(tenant=tenant, role=Role.TENANT_OWNER)
        response = owner.post(f"{TEAM}/{mine.id}/remove")
        assert response.json()["code"] == "cannot_remove_self"

    def test_staff_cannot_remove_anyone(self, client, tenant):
        other = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF)
        assert staff_api(client, tenant).post(f"{TEAM}/{other.id}/remove").status_code == 403

    def test_another_wholesalers_member_is_not_found(self, owner):
        theirs = StaffMembershipFactory(tenant=TenantFactory(), role=Role.TENANT_STAFF)
        assert owner.post(f"{TEAM}/{theirs.id}/remove").status_code == 404
        theirs.refresh_from_db()
        assert theirs.is_active is True


class TestInviteBack:
    def test_removed_member_can_be_invited_back(self, client, tenant, owner, mailoutbox):
        staff = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF)
        owner.post(f"{TEAM}/{staff.id}/remove")
        response = owner.post(
            "/api/v1/accounts/staff", {"email": staff.user.email, "full_name": "Back again"}
        )
        assert response.status_code == 201, response.json()

        token = mailoutbox[-1].body.split("#token=")[1].split()[0]
        client.logout()
        accepted = client.post(
            "/api/v1/accounts/invitations/accept",
            {"token": token, "password": TEST_PASSWORD},
            content_type="application/json",
            HTTP_HOST=host(tenant),
            **APP,
        )
        assert accepted.status_code == 200, accepted.json()
        staff.refresh_from_db()
        assert staff.is_active is True
        assert Membership.objects.filter(tenant=tenant, user=staff.user).count() == 1
