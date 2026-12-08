"""Reads. Other apps may call these."""

from django.db.models import Count, F, Max, Q
from django.utils import timezone

from .models import ADMIN_ROLES, Customer, CustomerActivity, Invitation, Membership, Role

# What the wholesaler sees: never cafés still confirming their email.
VISIBLE_STATUSES = [Customer.Status.PENDING, Customer.Status.APPROVED, Customer.Status.REJECTED]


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


def customers_for_admin(tenant):
    """A wholesaler's cafés, as their team sees them (pricing and the approval queue use this)."""
    sessions = "memberships__user__login_sessions"
    return (
        Customer.objects.for_tenant(tenant)
        .filter(status__in=VISIBLE_STATUSES)
        .select_related("decided_by", "ordering_paused_by", "activity")
        .prefetch_related("memberships__user")
        .annotate(
            # When anyone at the café last used this wholesaler's site ("last connection").
            last_signed_in_at=Max(
                f"{sessions}__last_used_at",
                filter=Q(**{f"{sessions}__tenant": F("tenant")}),
            )
        )
    )


def activities_for_admin(tenant):
    """The wholesaler's café types, with how many cafés have each."""
    return CustomerActivity.objects.for_tenant(tenant).annotate(
        customer_count=Count("customers", filter=Q(customers__status__in=VISIBLE_STATUSES))
    )


def team_members(tenant):
    """The wholesaler's owners and staff who can use the admin right now."""
    return (
        Membership.objects.for_tenant(tenant)
        .filter(role__in=ADMIN_ROLES, is_active=True)
        .select_related("user")
        .order_by("role", "user__full_name", "user__email")
    )


def open_invitations(tenant):
    """Invitations not yet used, cancelled or expired."""
    return Invitation.objects.for_tenant(tenant).filter(
        accepted_at=None, revoked_at=None, expires_at__gt=timezone.now()
    )


def admin_seats_used(tenant) -> int:
    """What counts toward the plan's "admin_users": active owners and staff, plus open
    invitations for owners or staff (so invites can't be used to go over the limit)."""
    members = team_members(tenant).count()
    invited = open_invitations(tenant).filter(role__in=ADMIN_ROLES).count()
    return members + invited


def customer_counts(tenant) -> dict:
    """{"pending", "approved", "rejected", "paused"}. Approved cafés count toward the plan;
    "paused" is the approved ones with ordering on hold (already counted in approved)."""
    visible = Customer.objects.for_tenant(tenant).filter(status__in=VISIBLE_STATUSES)
    return visible.aggregate(
        pending=Count("pk", filter=Q(status=Customer.Status.PENDING)),
        approved=Count("pk", filter=Q(status=Customer.Status.APPROVED)),
        rejected=Count("pk", filter=Q(status=Customer.Status.REJECTED)),
        paused=Count("pk", filter=Q(status=Customer.Status.APPROVED, ordering_paused=True)),
    )


def customer_contact_emails(customer) -> list[str]:
    """Everyone who orders for this customer (for order emails)."""
    return list(
        Membership.objects.for_tenant(customer.tenant)
        .filter(customer=customer, role=Role.CUSTOMER_USER, is_active=True, user__is_active=True)
        .values_list("user__email", flat=True)
    )


def person_name(user) -> str:
    """How a person is named on screens and in emails: their full name, else their email."""
    return (user.full_name or user.email) if user is not None else ""
