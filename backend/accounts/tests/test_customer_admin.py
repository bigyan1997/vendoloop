"""The admin's café screens: reference codes, café types, pausing ordering, inviting more
people, and the "last signed in" column. Every rule is checked across two wholesalers."""

import pytest

from accounts import services
from accounts.models import AuditEvent, Customer, CustomerActivity, Invitation, Membership, Role
from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory, CustomerFactory
from accounts.tests.helpers import login
from catalog.tests.helpers import Api, cafe_api, staff_api
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

CUSTOMERS = "/api/v1/accounts/customers"
ACTIVITIES = "/api/v1/accounts/activities"
NEW_CAFE = {
    "business_name": "Dockside Deli",
    "abn": "51824753556",
    "phone": "02 9123 4567",
    "street": "5 Pier St",
    "suburb": "Balmain",
    "state": "NSW",
    "postcode": "2041",
    "contact_name": "Sam Dock",
    "contact_email": "sam@dockside.test",
}


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 20, "admin_users": 5}))


@pytest.fixture
def other_tenant():
    return TenantFactory()


@pytest.fixture
def admin(client, tenant):
    return staff_api(client, tenant)


def cafe_login(client, membership) -> Api:
    access = login(client, membership.tenant, membership.user.email, TEST_PASSWORD).json()
    return Api(client, membership.tenant, access["access"])


class TestReferenceCode:
    def test_set_and_shown(self, admin, tenant):
        cafe = CustomerFactory(tenant=tenant)
        r = admin.patch(f"{CUSTOMERS}/{cafe.id}", {"reference_code": " ACC-001 "})
        assert r.status_code == 200, r.json()
        assert r.json()["reference_code"] == "ACC-001"

    def test_unique_ignoring_case_within_one_wholesaler(self, admin, tenant):
        CustomerFactory(tenant=tenant, reference_code="ACC-001")
        cafe = CustomerFactory(tenant=tenant)
        r = admin.patch(f"{CUSTOMERS}/{cafe.id}", {"reference_code": "acc-001"})
        assert r.status_code == 400
        assert r.json()["code"] == "duplicate_reference_code"

    def test_blank_is_fine_for_many_cafes(self, admin, tenant):
        CustomerFactory(tenant=tenant, reference_code="")
        cafe = CustomerFactory(tenant=tenant, reference_code="X1")
        assert admin.patch(f"{CUSTOMERS}/{cafe.id}", {"reference_code": ""}).status_code == 200

    def test_another_wholesaler_may_use_the_same_code(self, admin, tenant, other_tenant):
        CustomerFactory(tenant=other_tenant, reference_code="ACC-001")
        cafe = CustomerFactory(tenant=tenant)
        assert (
            admin.patch(f"{CUSTOMERS}/{cafe.id}", {"reference_code": "ACC-001"}).status_code == 200
        )

    def test_checked_when_adding_a_cafe(self, admin, tenant):
        CustomerFactory(tenant=tenant, reference_code="ACC-001")
        r = admin.post(CUSTOMERS, {**NEW_CAFE, "reference_code": "ACC-001"})
        assert r.status_code == 400
        assert r.json()["code"] == "duplicate_reference_code"
        assert not Customer.objects.filter(business_name="Dockside Deli").exists()


class TestCafeTypes:
    def test_create_list_rename_delete(self, admin, tenant):
        r = admin.post(ACTIVITIES, {"name": " Hotel "})
        assert r.status_code == 201
        activity_id = r.json()["id"]
        assert admin.post(ACTIVITIES, {"name": "hotel"}).json()["code"] == "duplicate_name"
        assert (
            admin.patch(f"{ACTIVITIES}/{activity_id}", {"name": "Hotels"}).json()["name"]
            == "Hotels"
        )
        assert [a["name"] for a in admin.get(ACTIVITIES).json()] == ["Hotels"]
        assert admin.delete(f"{ACTIVITIES}/{activity_id}").status_code == 204

    def test_give_a_cafe_a_type_and_count_it(self, admin, tenant):
        hotel = CustomerActivity.objects.create(tenant=tenant, name="Hotel")
        cafe = CustomerFactory(tenant=tenant)
        r = admin.patch(f"{CUSTOMERS}/{cafe.id}", {"activity": hotel.id})
        assert r.json()["activity"] == hotel.id
        assert r.json()["activity_name"] == "Hotel"
        assert admin.get(ACTIVITIES).json()[0]["customer_count"] == 1

    def test_cannot_delete_a_type_in_use(self, admin, tenant):
        hotel = CustomerActivity.objects.create(tenant=tenant, name="Hotel")
        CustomerFactory(tenant=tenant, activity=hotel)
        r = admin.delete(f"{ACTIVITIES}/{hotel.id}")
        assert r.status_code == 400
        assert r.json()["code"] == "activity_in_use"

    def test_another_wholesalers_type_is_refused(self, admin, tenant, other_tenant):
        theirs = CustomerActivity.objects.create(tenant=other_tenant, name="Hotel")
        cafe = CustomerFactory(tenant=tenant)
        r = admin.patch(f"{CUSTOMERS}/{cafe.id}", {"activity": theirs.id})
        assert r.status_code == 400
        assert "activity" in r.json()
        assert admin.patch(f"{ACTIVITIES}/{theirs.id}", {"name": "Mine"}).status_code == 404
        assert admin.delete(f"{ACTIVITIES}/{theirs.id}").status_code == 404
        assert admin.get(ACTIVITIES).json() == []

    def test_service_refuses_another_wholesalers_type_too(self, tenant, other_tenant):
        # Second lock: even if a caller skipped the serializer, the service says no.
        theirs = CustomerActivity.objects.create(tenant=other_tenant, name="Hotel")
        cafe = CustomerFactory(tenant=tenant)
        with pytest.raises(ValueError):
            services.update_customer_details(None, cafe, {"activity": theirs})
        cafe.refresh_from_db()
        assert cafe.activity is None

    def test_cafes_cannot_manage_types(self, client, tenant):
        assert cafe_api(client, tenant).get(ACTIVITIES).status_code == 403


class TestOrderingHold:
    def test_pause_and_resume_with_audit(self, admin, tenant):
        cafe = CustomerFactory(tenant=tenant)
        r = admin.post(f"{CUSTOMERS}/{cafe.id}/ordering-hold", {"paused": True, "note": "Overdue"})
        assert r.status_code == 200
        assert r.json()["ordering_paused"] is True
        assert r.json()["ordering_paused_note"] == "Overdue"
        staff = Membership.objects.get(tenant=tenant, role=Role.TENANT_STAFF).user
        # The note is shown with whoever wrote it, not "Your note".
        assert r.json()["ordering_paused_by"] == (staff.full_name or staff.email)
        assert r.json()["ordering_paused_at"]
        r = admin.post(f"{CUSTOMERS}/{cafe.id}/ordering-hold", {"paused": False, "note": "x"})
        assert r.json()["ordering_paused"] is False
        assert r.json()["ordering_paused_note"] == ""  # cleared on resume
        assert r.json()["ordering_paused_by"] is None
        assert r.json()["ordering_paused_at"] is None
        actions = list(
            AuditEvent.objects.filter(target_id=str(cafe.id)).values_list("action", flat=True)
        )
        assert "customer.ordering_paused" in actions
        assert "customer.ordering_resumed" in actions

    def test_paused_cafe_still_browses_but_sees_no_admin_note(self, client, admin, tenant):
        membership = CafeMembershipFactory(customer__tenant=tenant)
        admin.post(
            f"{CUSTOMERS}/{membership.customer.id}/ordering-hold",
            {"paused": True, "note": "Overdue invoices"},
        )
        cafe = cafe_login(client, membership)
        me = cafe.get("/api/v1/accounts/me").json()
        assert me["membership"]["customer"]["ordering_paused"] is True
        assert "Overdue" not in str(me)
        assert cafe.get("/api/v1/catalog/browse").status_code == 200

    def test_service_refuses_orders_when_paused_or_not_approved(self, tenant):
        cafe = CustomerFactory(tenant=tenant)
        services.ensure_can_place_orders(cafe)  # approved, not paused: fine
        cafe.ordering_paused = True
        with pytest.raises(services.OrderingPaused):
            services.ensure_can_place_orders(cafe)
        pending = CustomerFactory(tenant=tenant, status=Customer.Status.PENDING)
        with pytest.raises(services.NotApprovedToOrder):
            services.ensure_can_place_orders(pending)

    def test_another_wholesalers_cafe_is_404(self, admin, other_tenant):
        theirs = CustomerFactory(tenant=other_tenant)
        r = admin.post(f"{CUSTOMERS}/{theirs.id}/ordering-hold", {"paused": True})
        assert r.status_code == 404
        theirs.refresh_from_db()
        assert theirs.ordering_paused is False

    def test_cafes_cannot_pause_anyone(self, client, tenant):
        cafe = CustomerFactory(tenant=tenant)
        r = cafe_api(client, tenant).post(f"{CUSTOMERS}/{cafe.id}/ordering-hold", {"paused": True})
        assert r.status_code == 403


class TestInviteMorePeople:
    def test_invites_another_person_to_the_cafe(self, admin, tenant, mailoutbox):
        cafe = CustomerFactory(tenant=tenant)
        r = admin.post(
            f"{CUSTOMERS}/{cafe.id}/invite", {"email": "Manager@Cafe.test", "full_name": "Kim"}
        )
        assert r.status_code == 201, r.json()
        invitation = Invitation.objects.get(email="manager@cafe.test")
        assert invitation.customer == cafe
        assert invitation.role == Role.CUSTOMER_USER
        assert len(mailoutbox) == 1

    def test_not_for_a_rejected_cafe(self, admin, tenant):
        cafe = CustomerFactory(tenant=tenant, status=Customer.Status.REJECTED)
        r = admin.post(f"{CUSTOMERS}/{cafe.id}/invite", {"email": "a@b.test"})
        assert r.status_code == 400
        assert r.json()["code"] == "cafe_not_active"

    def test_not_twice(self, admin, tenant):
        cafe = CustomerFactory(tenant=tenant)
        admin.post(f"{CUSTOMERS}/{cafe.id}/invite", {"email": "a@b.test"})
        r = admin.post(f"{CUSTOMERS}/{cafe.id}/invite", {"email": "a@b.test"})
        assert r.status_code == 400

    def test_another_wholesalers_cafe_is_404(self, admin, other_tenant):
        theirs = CustomerFactory(tenant=other_tenant)
        assert (
            admin.post(f"{CUSTOMERS}/{theirs.id}/invite", {"email": "a@b.test"}).status_code == 404
        )
        assert not Invitation.objects.filter(email="a@b.test").exists()


class TestLastSignedIn:
    def test_shows_when_someone_at_the_cafe_last_signed_in_here(self, client, admin, tenant):
        membership = CafeMembershipFactory(customer__tenant=tenant)
        row = admin.get(f"{CUSTOMERS}/{membership.customer.id}").json()
        assert row["last_signed_in_at"] is None
        cafe_login(client, membership)
        row = admin.get(f"{CUSTOMERS}/{membership.customer.id}").json()
        assert row["last_signed_in_at"] is not None

    def test_sign_ins_at_another_wholesaler_dont_count(self, client, admin, tenant, other_tenant):
        membership = CafeMembershipFactory(customer__tenant=tenant)
        CafeMembershipFactory(customer__tenant=other_tenant, user=membership.user)
        login(client, other_tenant, membership.user.email, TEST_PASSWORD)
        row = admin.get(f"{CUSTOMERS}/{membership.customer.id}").json()
        assert row["last_signed_in_at"] is None


class TestAddWithoutInvite:
    def test_invite_is_sent_by_default(self, admin, tenant, mailoutbox):
        r = admin.post(CUSTOMERS, NEW_CAFE)
        assert r.status_code == 201, r.json()
        assert Invitation.objects.filter(email="sam@dockside.test").exists()
        assert len(mailoutbox) == 1

    def test_can_add_without_sending_anything(self, admin, tenant, mailoutbox):
        data = {k: v for k, v in NEW_CAFE.items() if not k.startswith("contact_")}
        r = admin.post(CUSTOMERS, {**data, "send_invite": False})
        assert r.status_code == 201, r.json()
        assert r.json()["status"] == "approved"
        assert not Invitation.objects.filter(tenant=tenant).exists()
        assert mailoutbox == []

    def test_sending_needs_an_email(self, admin):
        data = {k: v for k, v in NEW_CAFE.items() if k != "contact_email"}
        r = admin.post(CUSTOMERS, data)
        assert r.status_code == 400
        assert "contact_email" in r.json()

    def test_still_counts_towards_the_plan(self, client):
        tenant = TenantFactory(plan=PlanFactory(limits={"customers": 0, "admin_users": 5}))
        r = staff_api(client, tenant).post(CUSTOMERS, {**NEW_CAFE, "send_invite": False})
        assert r.status_code == 403
        assert r.json()["code"] == "plan_limit_reached"


class TestAdminSendsResetLink:
    def test_sends_a_link_to_a_contact_of_that_customer(self, admin, tenant, mailoutbox):
        membership = CafeMembershipFactory(customer__tenant=tenant)
        r = admin.post(
            f"{CUSTOMERS}/{membership.customer.id}/send-password-reset",
            {"email": membership.user.email.upper()},
        )
        assert r.status_code == 200, r.json()
        assert len(mailoutbox) == 1
        assert mailoutbox[0].to == [membership.user.email]
        assert "/reset-password#uid=" in mailoutbox[0].body
        assert AuditEvent.objects.filter(action="password.reset_sent_by_admin").exists()

    def test_refuses_someone_who_isnt_that_customers_login(self, admin, tenant, mailoutbox):
        cafe = CustomerFactory(tenant=tenant)
        other = CafeMembershipFactory(customer__tenant=tenant)  # another customer's person
        r = admin.post(f"{CUSTOMERS}/{cafe.id}/send-password-reset", {"email": other.user.email})
        assert r.status_code == 400
        assert r.json()["code"] == "not_a_contact"
        assert mailoutbox == []

    def test_another_wholesalers_customer_is_404(self, admin, other_tenant, mailoutbox):
        theirs = CafeMembershipFactory(customer__tenant=other_tenant)
        r = admin.post(
            f"{CUSTOMERS}/{theirs.customer.id}/send-password-reset", {"email": theirs.user.email}
        )
        assert r.status_code == 404
        assert mailoutbox == []

    def test_customers_cannot_use_it(self, client, tenant):
        cafe = CustomerFactory(tenant=tenant)
        r = cafe_api(client, tenant).post(
            f"{CUSTOMERS}/{cafe.id}/send-password-reset", {"email": "a@b.test"}
        )
        assert r.status_code == 403


class TestOrderingTerms:
    """A customer's own minimum order and payment terms; blank = the wholesaler's."""

    def test_set_and_clear(self, admin, tenant):
        cafe = CustomerFactory(tenant=tenant)
        r = admin.patch(
            f"{CUSTOMERS}/{cafe.id}",
            {"minimum_order_override": "0.00", "payment_terms_days_override": 30},
        )
        assert r.status_code == 200, r.json()
        assert (r.json()["minimum_order_override"], r.json()["payment_terms_days_override"]) == (
            "0.00",
            30,
        )
        r = admin.patch(
            f"{CUSTOMERS}/{cafe.id}",
            {"minimum_order_override": None, "payment_terms_days_override": None},
        )
        cafe.refresh_from_db()
        assert cafe.minimum_order_override is None and cafe.payment_terms_days_override is None

    @pytest.mark.parametrize(
        "data",
        [
            {"minimum_order_override": "-5"},
            {"payment_terms_days_override": 91},
            {"payment_terms_days_override": -1},
        ],
    )
    def test_bad_values_are_refused(self, admin, tenant, data):
        cafe = CustomerFactory(tenant=tenant)
        assert admin.patch(f"{CUSTOMERS}/{cafe.id}", data).status_code == 400

    def test_cafes_cant_set_their_own_terms(self, client, tenant):
        membership = CafeMembershipFactory(customer__tenant=tenant, customer__status="approved")
        api = cafe_login(client, membership)
        r = api.patch(f"{CUSTOMERS}/{membership.customer.id}", {"minimum_order_override": "0"})
        assert r.status_code == 403


def test_new_application_email_links_to_the_customer_page(
    tenant, django_capture_on_commit_callbacks
):
    from django.core import mail

    from accounts.tests.factories import StaffMembershipFactory

    StaffMembershipFactory(tenant=tenant, role=Role.TENANT_OWNER)
    cafe = CustomerFactory(tenant=tenant, status=Customer.Status.PENDING)
    services._notify_admins_of_application(cafe)
    assert f"/admin/cafes/{cafe.pk}" in mail.outbox[0].body


def test_audit_log_stores_money_and_dates_as_text(tenant):
    from datetime import date
    from decimal import Decimal

    from accounts.audit import record

    event = record("x.y", tenant=tenant, amount=Decimal("12.50"), day=date(2026, 12, 8))
    event.refresh_from_db()
    assert event.data == {"amount": "12.50", "day": "2026-12-08"}
