"""Who may call an endpoint, based on their membership at *this* wholesaler.

Pair with the default IsAuthenticated. Each checks the site the request was made on,
so a Northside membership never grants anything on Bakehouse's site.
"""

from rest_framework.permissions import BasePermission

from . import two_factor
from .models import Role
from .selectors import current_membership


class IsTenantMember(BasePermission):
    message = "You don't have access to this wholesaler."

    def has_permission(self, request, view):
        return current_membership(request) is not None


class _AdminWithTwoFactor(BasePermission):
    """Admins must have two-factor sign-in turned on before they can use admin features."""

    def _check(self, request, allowed: bool) -> bool:
        if not allowed:
            return False
        if not two_factor.is_enabled(request.user):
            self.message = "Turn on two-factor sign-in to use the wholesaler admin."
            self.code = "two_factor_setup_required"
            return False
        return True


class IsTenantAdmin(_AdminWithTwoFactor):
    """Wholesaler owners and staff (with two-factor sign-in on)."""

    message = "Only the wholesaler's team can do this."

    def has_permission(self, request, view):
        membership = current_membership(request)
        return self._check(request, membership is not None and membership.is_admin)


class IsTenantOwner(_AdminWithTwoFactor):
    message = "Only the account owner can do this."

    def has_permission(self, request, view):
        membership = current_membership(request)
        return self._check(request, membership is not None and membership.role == Role.TENANT_OWNER)


class IsApprovedCustomer(BasePermission):
    """Cafés whose account the wholesaler has approved. Guards every ordering endpoint."""

    message = "Your account is waiting for the wholesaler's approval."

    def has_permission(self, request, view):
        from . import view_as

        if view_as.current(request) is not None:  # staff viewing as an approved customer
            return True
        membership = current_membership(request)
        return (
            membership is not None
            and membership.role == Role.CUSTOMER_USER
            and membership.customer.can_order
        )
