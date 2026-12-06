"""Who may call an endpoint, based on their membership at *this* wholesaler.

Pair with the default IsAuthenticated. Each checks the site the request was made on,
so a Northside membership never grants anything on Bakehouse's site.
"""

from rest_framework.permissions import BasePermission

from .models import Role
from .selectors import current_membership


class IsTenantMember(BasePermission):
    message = "You don't have access to this wholesaler."

    def has_permission(self, request, view):
        return current_membership(request) is not None


class IsTenantAdmin(BasePermission):
    """Wholesaler owners and staff."""

    message = "Only the wholesaler's team can do this."

    def has_permission(self, request, view):
        membership = current_membership(request)
        return membership is not None and membership.is_admin


class IsTenantOwner(BasePermission):
    message = "Only the account owner can do this."

    def has_permission(self, request, view):
        membership = current_membership(request)
        return membership is not None and membership.role == Role.TENANT_OWNER


class IsApprovedCustomer(BasePermission):
    """Cafés whose account the wholesaler has approved. Guards every ordering endpoint."""

    message = "Your account is waiting for the wholesaler's approval."

    def has_permission(self, request, view):
        membership = current_membership(request)
        return (
            membership is not None
            and membership.role == Role.CUSTOMER_USER
            and membership.customer.can_order
        )
