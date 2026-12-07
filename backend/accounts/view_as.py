"""View as customer: a wholesaler's owner or staff sees the ordering site exactly as one
customer does, and (once orders exist) orders on their behalf.

Rules (agreed 07/12/2026):
- Only owners and staff with two-factor on can start it, for an approved customer of their
  own wholesaler. (TODO(phase4): sales reps too, once the sales module exists.)
- The browser gets a random pass, sent in the X-View-As header. Only its hash is stored.
  It works only together with the same staff member's own login, on the same wholesaler's
  site, until it expires (60 minutes) or they press Exit.
- It never signs anyone in as the customer. Account endpoints (password, two-factor, devices)
  ignore it and act on the staff member's own login. Only customer-facing ordering endpoints
  use `acting_customer()`.
- Starting and ending are audit-logged; orders will record the staff member as "placed by".
- Cutoffs, minimum order, privacy groups and "ordering paused" apply exactly as for the
  customer.
"""

import hashlib
import secrets
from datetime import timedelta

from django.utils import timezone

from common.errors import DomainError

from . import audit, two_factor
from .models import ADMIN_ROLES, Customer, ViewAsSession
from .selectors import current_membership

LIFETIME = timedelta(minutes=60)
HEADER = "HTTP_X_VIEW_AS"


class CannotViewAs(DomainError):
    code = "cannot_view_as"
    default_message = "You can only view the ordering site as an approved customer."


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _is_admin(request) -> bool:
    membership = current_membership(request)
    return (
        membership is not None
        and membership.role in ADMIN_ROLES
        and two_factor.is_enabled(request.user)
    )


def start(request, customer: Customer) -> tuple[str, ViewAsSession]:
    if customer.status != Customer.Status.APPROVED or customer.tenant_id != request.tenant.pk:
        raise CannotViewAs()
    token = secrets.token_urlsafe(32)
    session = ViewAsSession.objects.create(
        tenant=request.tenant,
        staff=request.user,
        customer=customer,
        token_hash=_hash(token),
        expires_at=timezone.now() + LIFETIME,
    )
    audit.record(
        "customer.view_as_started",
        tenant=request.tenant,
        actor=request.user,
        target=customer,
        request=request,
    )
    return token, session


def current(request) -> ViewAsSession | None:
    """The live view-as session for this request, or None. Cached on the request."""
    if hasattr(request, "_vl_view_as"):
        return request._vl_view_as
    session = None
    token = request.META.get(HEADER, "")
    if (
        token
        and len(token) <= 100
        and request.tenant is not None
        and request.user.is_authenticated
        and _is_admin(request)
    ):
        session = (
            ViewAsSession.objects.for_tenant(request.tenant)
            .filter(
                token_hash=_hash(token),
                staff=request.user,
                ended_at=None,
                expires_at__gt=timezone.now(),
                customer__status=Customer.Status.APPROVED,
            )
            .select_related("customer")
            .first()
        )
    request._vl_view_as = session
    return session


def acting_customer(request) -> Customer | None:
    """Who the ordering endpoints act for: the customer being viewed, or the signed-in
    customer's own business."""
    session = current(request)
    if session is not None:
        return session.customer
    membership = current_membership(request)
    return membership.customer if membership is not None else None


def end(request) -> None:
    session = current(request)
    if session is None:
        return
    session.ended_at = timezone.now()
    session.save(update_fields=["ended_at", "updated_at"])
    audit.record(
        "customer.view_as_ended",
        tenant=request.tenant,
        actor=request.user,
        target=session.customer,
        request=request,
    )
