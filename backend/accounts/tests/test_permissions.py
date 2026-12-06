import pytest
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from accounts.models import Customer, Role
from accounts.permissions import IsApprovedCustomer, IsTenantAdmin, IsTenantOwner
from accounts.tests.factories import CafeMembershipFactory, StaffMembershipFactory


def allowed(permission, membership, tenant=None):
    request = APIRequestFactory().get("/")
    request.tenant = tenant or membership.tenant
    force_authenticate(request, user=membership.user)
    drf_request = APIView().initialize_request(request)
    drf_request.tenant = request.tenant
    return permission().has_permission(drf_request, None)


@pytest.mark.django_db
class TestPermissions:
    def test_only_approved_cafes_can_order(self):
        for status in Customer.Status:
            membership = CafeMembershipFactory(customer__status=status)
            assert allowed(IsApprovedCustomer, membership) is (status == "approved")

    def test_staff_are_not_customers(self):
        assert allowed(IsApprovedCustomer, StaffMembershipFactory()) is False

    def test_admin_and_owner(self):
        owner = StaffMembershipFactory(role=Role.TENANT_OWNER)
        staff = StaffMembershipFactory(role=Role.TENANT_STAFF)
        cafe = CafeMembershipFactory()
        assert allowed(IsTenantAdmin, owner) and allowed(IsTenantAdmin, staff)
        assert not allowed(IsTenantAdmin, cafe)
        assert allowed(IsTenantOwner, owner) and not allowed(IsTenantOwner, staff)

    def test_membership_at_another_wholesaler_grants_nothing_here(self):
        owner_elsewhere = StaffMembershipFactory(role=Role.TENANT_OWNER)
        here = CafeMembershipFactory().tenant
        assert allowed(IsTenantAdmin, owner_elsewhere, tenant=here) is False

    def test_inactive_membership_grants_nothing(self):
        assert allowed(IsTenantAdmin, StaffMembershipFactory(is_active=False)) is False
