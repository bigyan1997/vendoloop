import pytest
from django.core import mail

from accounts.models import AuditEvent, Customer, Role
from accounts.tests.factories import (
    TEST_PASSWORD,
    CafeMembershipFactory,
    CustomerFactory,
    StaffMembershipFactory,
)
from accounts.tests.helpers import APP, bearer, host, login
from tenants.tests.factories import PlanFactory, TenantFactory

CUSTOMERS = "/api/v1/accounts/customers"


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 2}))


@pytest.fixture
def staff_access(client, tenant):
    staff = StaffMembershipFactory(tenant=tenant, role=Role.TENANT_STAFF)
    return login(client, tenant, staff.user.email, TEST_PASSWORD).json()["access"]


def pending_cafe(tenant, email="sam@littlebean.com.au"):
    return CafeMembershipFactory(
        customer__tenant=tenant, customer__status="pending", user__email=email
    ).customer


def get(client, tenant, url, access):
    return client.get(url, HTTP_HOST=host(tenant), **bearer(access))


def post(client, tenant, url, access):
    return client.post(url, HTTP_HOST=host(tenant), **APP, **bearer(access))


class TestQueue:
    def test_lists_pending_applications(self, client, tenant, staff_access):
        cafe = pending_cafe(tenant)
        CustomerFactory(tenant=tenant, status="approved")

        data = get(client, tenant, f"{CUSTOMERS}?status=pending", staff_access).json()

        assert [c["id"] for c in data] == [cafe.id]
        assert data[0]["contacts"][0]["email"] == "sam@littlebean.com.au"

    def test_unconfirmed_signups_are_never_shown(self, client, tenant, staff_access):
        CustomerFactory(tenant=tenant, status="unverified")
        assert get(client, tenant, CUSTOMERS, staff_access).json() == []

    def test_only_this_wholesalers_cafes_are_listed(self, client, tenant, staff_access):
        pending_cafe(TenantFactory())
        assert get(client, tenant, CUSTOMERS, staff_access).json() == []

    def test_another_wholesalers_cafe_returns_404(self, client, tenant, staff_access):
        other = pending_cafe(TenantFactory())
        assert get(client, tenant, f"{CUSTOMERS}/{other.id}", staff_access).status_code == 404
        response = post(client, tenant, f"{CUSTOMERS}/{other.id}/approve", staff_access)
        assert response.status_code == 404
        other.refresh_from_db()
        assert other.status == "pending"

    def test_cafe_users_cannot_see_the_queue(self, client, tenant):
        cafe_user = CafeMembershipFactory(customer__tenant=tenant)
        access = login(client, tenant, cafe_user.user.email, TEST_PASSWORD).json()["access"]
        assert get(client, tenant, CUSTOMERS, access).status_code == 403


class TestDecisions:
    def test_approve(self, client, tenant, staff_access):
        cafe = pending_cafe(tenant)

        response = post(client, tenant, f"{CUSTOMERS}/{cafe.id}/approve", staff_access)

        assert response.status_code == 200
        cafe.refresh_from_db()
        assert cafe.status == Customer.Status.APPROVED and cafe.can_order
        assert cafe.decided_by is not None and cafe.decided_at is not None
        assert mail.outbox[-1].to == ["sam@littlebean.com.au"]
        assert "approved" in mail.outbox[-1].subject
        assert AuditEvent.objects.filter(action="customer.approved", target_id=str(cafe.id))

    def test_reject(self, client, tenant, staff_access):
        cafe = pending_cafe(tenant)

        post(client, tenant, f"{CUSTOMERS}/{cafe.id}/reject", staff_access)

        cafe.refresh_from_db()
        assert cafe.status == Customer.Status.REJECTED and not cafe.can_order
        assert "application" in mail.outbox[-1].subject.lower()
        assert AuditEvent.objects.filter(action="customer.rejected")

    def test_cannot_decide_twice(self, client, tenant, staff_access):
        cafe = pending_cafe(tenant)
        post(client, tenant, f"{CUSTOMERS}/{cafe.id}/approve", staff_access)
        response = post(client, tenant, f"{CUSTOMERS}/{cafe.id}/reject", staff_access)
        assert response.json()["code"] == "not_pending"

    def test_plan_limit_counts_approved_cafes_only(self, client, tenant, staff_access):
        CustomerFactory(tenant=tenant, status="approved")
        first, second = pending_cafe(tenant, "a@cafe.com.au"), pending_cafe(tenant, "b@cafe.com.au")

        assert (
            post(client, tenant, f"{CUSTOMERS}/{first.id}/approve", staff_access).status_code == 200
        )
        blocked = post(client, tenant, f"{CUSTOMERS}/{second.id}/approve", staff_access)

        assert blocked.status_code == 403
        assert blocked.json()["code"] == "plan_limit_reached"
        second.refresh_from_db()
        assert second.status == "pending"  # nothing deleted or changed
