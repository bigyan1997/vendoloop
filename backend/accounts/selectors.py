"""Reads. Other apps may call these."""

from .models import ADMIN_ROLES, Membership


def get_membership(user, tenant) -> Membership | None:
    """The user's active membership at this wholesaler, or None."""
    if tenant is None or not user.is_authenticated:
        return None
    return (
        Membership.objects.for_tenant(tenant)
        .select_related("customer")
        .filter(user=user, is_active=True)
        .first()
    )


def current_membership(request) -> Membership | None:
    """Same, cached on the request so permission checks don't repeat the query."""
    if not hasattr(request, "_vl_membership"):
        request._vl_membership = get_membership(request.user, request.tenant)
    return request._vl_membership


def admin_memberships(tenant):
    """Owners and staff of a wholesaler (who get emails about new applications)."""
    return (
        Membership.objects.for_tenant(tenant)
        .filter(role__in=ADMIN_ROLES, is_active=True, user__is_active=True)
        .select_related("user")
    )
