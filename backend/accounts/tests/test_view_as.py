"""View as customer: staff see the ordering site as one customer, safely."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import (
    AuditEvent,
    Customer,
    LoginSession,
    Membership,
    Role,
    ViewAsSession,
)
from accounts.tests.factories import (
    TEST_PASSWORD,
    CafeMembershipFactory,
    CustomerFactory,
    StaffMembershipFactory,
)
from accounts.tests.helpers import login
from catalog.models import PrivacyGroup
from catalog.tests.factories import CategoryFactory, VariantFactory
from catalog.tests.helpers import Api, cafe_api, staff_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

BROWSE = "/api/v1/catalog/browse"
ME = "/api/v1/accounts/me"


@pytest.fixture
def tenant():
    return TenantFactory()


@pytest.fixture
def admin(client, tenant):
    return staff_api(client, tenant)


@pytest.fixture
def customer(tenant):
    return CustomerFactory(tenant=tenant, business_name="Little Bean")


def start(api, customer):
    return api.post(f"/api/v1/accounts/customers/{customer.id}/view-as")


def as_customer(api, token):
    """The same signed-in staff member, sending the view-as pass."""
    api.headers = {**api.headers, "HTTP_X_VIEW_AS": token}
    return api


def names(api):
    return {p["name"] for c in api.get(BROWSE).json() for p in c["products"]}


class TestViewing:
    def test_staff_see_the_site_as_the_customer(self, admin, tenant, customer):
        category = CategoryFactory(tenant=tenant)
        VariantFactory(product__category=category, product__name="Bread")
        hidden = VariantFactory(product__category=category, product__name="Wagyu").product
        hidden.privacy_groups.add(PrivacyGroup.objects.create(tenant=tenant, name="Hotels"))

        assert admin.get(BROWSE).status_code == 403  # admins aren't customers by themselves
        r = start(admin, customer)
        assert r.status_code == 201, r.json()
        viewer = as_customer(admin, r.json()["token"])

        assert names(viewer) == {"Bread"}  # the customer's view: privacy groups apply
        me = viewer.get(ME).json()
        assert me["viewing_as"]["customer"]["business_name"] == "Little Bean"
        assert me["membership"]["role"] == Role.TENANT_STAFF  # still themselves
        assert AuditEvent.objects.filter(action="customer.view_as_started").exists()

    def test_exit_ends_it(self, admin, customer):
        viewer = as_customer(admin, start(admin, customer).json()["token"])
        assert viewer.post("/api/v1/accounts/view-as/end").status_code == 204
        assert viewer.get(BROWSE).status_code == 403
        assert viewer.get(ME).json()["viewing_as"] is None
        assert AuditEvent.objects.filter(action="customer.view_as_ended").exists()

    def test_expires(self, admin, customer):
        viewer = as_customer(admin, start(admin, customer).json()["token"])
        ViewAsSession.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert viewer.get(BROWSE).status_code == 403

    def test_only_the_token_hash_is_stored(self, admin, customer):
        token = start(admin, customer).json()["token"]
        assert not ViewAsSession.objects.filter(token_hash=token).exists()


class TestWhoCanStart:
    def test_only_approved_customers(self, admin, tenant):
        pending = CustomerFactory(tenant=tenant, status=Customer.Status.PENDING)
        r = start(admin, pending)
        assert r.status_code == 400
        assert r.json()["code"] == "cannot_view_as"

    def test_another_wholesalers_customer_is_404(self, admin):
        assert start(admin, CustomerFactory(tenant=TenantFactory())).status_code == 404

    def test_customers_cannot(self, client, tenant, customer):
        assert start(cafe_api(client, tenant), customer).status_code == 403


class TestStolenOrStalePasses:
    def test_useless_to_another_staff_member(self, client, tenant, customer):
        token = start(staff_api(client, tenant), customer).json()["token"]
        other = as_customer(staff_api(client, tenant), token)
        assert other.get(BROWSE).status_code == 403
        assert other.get(ME).json()["viewing_as"] is None

    def test_useless_to_a_customer(self, client, tenant, customer, admin):
        token = start(admin, customer).json()["token"]
        membership = CafeMembershipFactory(customer__tenant=tenant)
        access = login(client, tenant, membership.user.email, TEST_PASSWORD).json()["access"]
        thief = as_customer(Api(client, tenant, access), token)
        assert thief.get(ME).json()["viewing_as"] is None
        assert thief.get(ME).json()["membership"]["customer"]["id"] == membership.customer.id

    def test_useless_on_another_wholesalers_site(self, client, customer, admin):
        token = start(admin, customer).json()["token"]
        elsewhere = TenantFactory()
        staff = StaffMembershipFactory(tenant=elsewhere, role=Role.TENANT_STAFF)
        access = login(client, elsewhere, staff.user.email, TEST_PASSWORD).json()["access"]
        assert as_customer(Api(client, elsewhere, access), token).get(BROWSE).status_code == 403

    def test_stops_when_the_staff_member_is_removed(self, admin, tenant, customer):
        viewer = as_customer(admin, start(admin, customer).json()["token"])
        Membership.objects.filter(tenant=tenant, role=Role.TENANT_STAFF).update(is_active=False)
        assert viewer.get(BROWSE).status_code == 403

    def test_stops_if_the_customer_is_no_longer_approved(self, admin, customer):
        viewer = as_customer(admin, start(admin, customer).json()["token"])
        Customer.objects.filter(pk=customer.pk).update(status=Customer.Status.REJECTED)
        assert viewer.get(BROWSE).status_code == 403

    def test_cannot_touch_the_customers_own_security(self, admin, customer):
        """Account endpoints act on the staff member's own login, never the customer's."""
        viewer = as_customer(admin, start(admin, customer).json()["token"])
        staff_user = Membership.objects.get(role=Role.TENANT_STAFF).user
        sessions = viewer.get("/api/v1/accounts/sessions").json()
        own = LoginSession.objects.filter(user=staff_user, revoked_at=None)
        assert {s["id"] for s in sessions} == set(own.values_list("pk", flat=True))
        me = viewer.get(ME).json()
        assert me["user"]["email"] == staff_user.email
