"""Admin dashboard overview, branding, and editing a café's details."""

import pytest
from django.utils import timezone

from accounts.models import AuditEvent, Role
from accounts.tests.factories import CustomerFactory
from catalog.tests.factories import ProductFactory
from catalog.tests.helpers import cafe_api, staff_api
from pricing.tests.factories import PriceListFactory
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

OVERVIEW = "/api/v1/tenant-settings/overview"
BRANDING = "/api/v1/tenant-settings/branding"
LIMITS = {"customers": 30, "products": 300, "price_lists": 2, "admin_users": 1, "pages": 3}


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits=LIMITS))


class TestOverview:
    def test_counts_and_limits(self, client, tenant):
        api = staff_api(client, tenant, role=Role.TENANT_OWNER)
        CustomerFactory(tenant=tenant, status="pending")
        CustomerFactory(tenant=tenant, status="approved")
        CustomerFactory(tenant=tenant, status="unverified")  # never shown to the wholesaler
        ProductFactory(category__tenant=tenant)
        ProductFactory(category__tenant=tenant, archived_at=timezone.now())
        PriceListFactory(tenant=tenant)
        data = api.get(OVERVIEW).json()
        assert data["usage"] == {
            "customers": {"used": 1, "limit": 30},
            "products": {"used": 1, "limit": 300},
            "price_lists": {"used": 1, "limit": 2},
            "admin_users": {"used": 1, "limit": 1},
            "pages": {"used": 0, "limit": 3},
        }
        assert data["attention"] == {"pending_customers": 1, "open_invitations": 0}

    def test_only_counts_this_wholesaler(self, client, tenant):
        other = TenantFactory(plan=tenant.plan)
        CustomerFactory(tenant=other, status="pending")
        ProductFactory(category__tenant=other)
        data = staff_api(client, tenant).get(OVERVIEW).json()
        assert data["attention"]["pending_customers"] == 0
        assert data["usage"]["products"]["used"] == 0

    def test_cafes_cannot_see_it(self, client, tenant):
        assert cafe_api(client, tenant).get(OVERVIEW).status_code == 403


class TestBranding:
    def test_owner_sets_and_clears_the_colour(self, client, tenant):
        api = staff_api(client, tenant, role=Role.TENANT_OWNER)
        assert api.patch(BRANDING, {"brand_color": "#2F6B3A"}).json() == {"brand_color": "#2F6B3A"}
        tenant.refresh_from_db()
        assert tenant.brand_color == "#2F6B3A"
        assert AuditEvent.objects.filter(action="tenant.branding.updated").exists()
        assert api.patch(BRANDING, {"brand_color": ""}).json() == {"brand_color": ""}

    @pytest.mark.parametrize("bad", ["red", "#12345", "#GGGGGG", "javascript:alert(1)"])
    def test_only_hex_colours(self, client, tenant, bad):
        api = staff_api(client, tenant, role=Role.TENANT_OWNER)
        assert api.patch(BRANDING, {"brand_color": bad}).status_code == 400

    def test_staff_can_see_but_not_change(self, client, tenant):
        api = staff_api(client, tenant)
        assert api.get(BRANDING).status_code == 200
        assert api.patch(BRANDING, {"brand_color": "#000000"}).status_code == 403


class TestEditCafe:
    def test_admin_corrects_details(self, client, tenant):
        cafe = CustomerFactory(tenant=tenant, phone="02 9123 4567")
        api = staff_api(client, tenant)
        url = f"/api/v1/accounts/customers/{cafe.id}"
        data = api.patch(url, {"phone": "0412 345 678", "suburb": "Glebe"}).json()
        assert (data["phone"], data["suburb"]) == ("0412 345 678", "Glebe")
        event = AuditEvent.objects.get(action="customer.updated")
        assert event.data["changes"]["suburb"] == ["Sydney", "Glebe"]

    def test_status_cannot_be_changed_here(self, client, tenant):
        cafe = CustomerFactory(tenant=tenant, status="pending")
        staff_api(client, tenant).patch(
            f"/api/v1/accounts/customers/{cafe.id}", {"status": "approved"}
        )
        cafe.refresh_from_db()
        assert cafe.status == "pending"

    def test_bad_abn_is_refused(self, client, tenant):
        cafe = CustomerFactory(tenant=tenant)
        response = staff_api(client, tenant).patch(
            f"/api/v1/accounts/customers/{cafe.id}", {"abn": "12 345 678 901"}
        )
        assert response.status_code == 400

    def test_another_wholesalers_cafe_is_not_found(self, client, tenant):
        theirs = CustomerFactory(tenant=TenantFactory())
        response = staff_api(client, tenant).patch(
            f"/api/v1/accounts/customers/{theirs.id}", {"suburb": "Hacked"}
        )
        assert response.status_code == 404
