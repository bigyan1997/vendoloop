"""Invitations: the wholesaler adds a café or a team member, who sets up their login.

Rules:
- Café invites come from owners or staff; the café is approved straight away, so it counts
  against the plan's `customers` limit.
- Staff invites come from owners only and count against `admin_users` (active owners and
  staff plus invitations still open).
- Accepting needs proof of the email address:
  * no login yet: the link itself proves it (it was emailed there); they choose a password.
  * a confirmed login: they must be signed in as that person, or give that login's password.
  * an unconfirmed login (possibly someone squatting on the email): the link proves the real
    owner is here, so they set a new password and every old session is signed out.
"""

import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone

from common.errors import DomainError
from tenants.entitlements import require_within_limit
from tenants.models import Tenant
from tenants.selectors import tenant_url

from . import audit, emails, selectors
from .models import ADMIN_ROLES, Customer, Invitation, Membership, Role, User, normalise_email
from .services import check_reference_code_free
from .sessions import sign_out_everywhere

INVITE_LIFETIME = timedelta(days=7)


class InvitationInvalid(DomainError):
    code = "invitation_invalid"
    default_message = "This invitation link is invalid, has expired or has already been used."


class AlreadyMember(DomainError):
    code = "already_member"
    default_message = "This person already has access to this wholesaler."


class NeedsSignIn(DomainError):
    status_code = 401
    code = "needs_sign_in"
    default_message = "You already have a Vendoloop login. Sign in, or enter your password."


class OwnerOnly(DomainError):
    status_code = 403
    code = "owner_only"
    default_message = "Only the account owner can invite team members."


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _issue(invitation: Invitation) -> str:
    """Give the invitation a fresh token and expiry; returns the token for the email link."""
    token = secrets.token_urlsafe(32)
    invitation.token_hash = _hash(token)
    invitation.expires_at = timezone.now() + INVITE_LIFETIME
    return token


def invite_link(tenant, token: str) -> str:
    return tenant_url(tenant, f"/accept-invite#token={token}")


def _send(invitation: Invitation, token: str) -> None:
    link = invite_link(invitation.tenant, token)
    transaction.on_commit(lambda: emails.invitation(invitation, link))


def _ensure_not_member(tenant, email: str) -> None:
    # Someone removed from the team (inactive membership) can be invited again.
    if Membership.objects.for_tenant(tenant).filter(user__email=email, is_active=True).exists():
        raise AlreadyMember()


open_invitations = selectors.open_invitations


@transaction.atomic
def add_customer_and_invite(
    request,
    *,
    contact_name: str = "",
    contact_email: str = "",
    send_invite: bool = True,
    **business,
) -> Customer:
    """The wholesaler adds a customer (approved straight away). With send_invite, its contact
    gets an email to set a password; otherwise invite them later from the customer's page."""
    tenant = Tenant.objects.select_for_update().get(pk=request.tenant.pk)
    email = normalise_email(contact_email) if send_invite else ""
    if email:
        _ensure_not_member(tenant, email)
    approved = Customer.objects.for_tenant(tenant).filter(status=Customer.Status.APPROVED).count()
    require_within_limit(tenant, "customers", approved + 1)
    check_reference_code_free(tenant, business.get("reference_code", ""))

    customer = Customer(
        tenant=tenant,
        status=Customer.Status.APPROVED,
        decided_at=timezone.now(),
        decided_by=request.user,
        **business,
    )
    customer.full_clean()
    customer.save()
    audit.record(
        "customer.added", tenant=tenant, actor=request.user, target=customer, request=request,
        invited=bool(email),
    )  # fmt: skip
    if email:
        invitation = Invitation(
            tenant=tenant,
            email=email,
            role=Role.CUSTOMER_USER,
            customer=customer,
            full_name=contact_name,
            invited_by=request.user,
        )
        token = _issue(invitation)
        invitation.save()
        _send(invitation, token)
    return customer


class CafeNotActive(DomainError):
    code = "cafe_not_active"
    default_message = "This customer's application wasn't approved, so no one can be invited to it."


@transaction.atomic
def invite_cafe_contact(request, customer: Customer, *, email: str, full_name: str) -> Invitation:
    """Another person who orders for an existing café, e.g. its manager. Logins don't count
    towards any plan limit (only cafés do)."""
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    if customer.status not in (Customer.Status.APPROVED, Customer.Status.PENDING):
        raise CafeNotActive()
    tenant = customer.tenant
    email = normalise_email(email)
    _ensure_not_member(tenant, email)
    if open_invitations(tenant).filter(email=email).exists():
        raise AlreadyMember("This person already has an invitation waiting.")
    invitation = Invitation(
        tenant=tenant,
        email=email,
        role=Role.CUSTOMER_USER,
        customer=customer,
        full_name=full_name,
        invited_by=request.user,
    )
    token = _issue(invitation)
    invitation.save()
    audit.record(
        "customer.contact_invited", tenant=tenant, actor=request.user, target=customer,
        request=request, email=email,
    )  # fmt: skip
    _send(invitation, token)
    return invitation


_admin_seats_used = selectors.admin_seats_used


@transaction.atomic
def invite_staff(request, *, email: str, full_name: str, role: str = Role.TENANT_STAFF):
    tenant = Tenant.objects.select_for_update().get(pk=request.tenant.pk)
    email = normalise_email(email)
    _ensure_not_member(tenant, email)
    if open_invitations(tenant).filter(email=email).exists():
        raise AlreadyMember("This person already has an invitation waiting.")
    require_within_limit(tenant, "admin_users", _admin_seats_used(tenant) + 1)
    invitation = Invitation(
        tenant=tenant, email=email, role=role, full_name=full_name, invited_by=request.user
    )
    token = _issue(invitation)
    invitation.save()
    audit.record(
        "staff.invited", tenant=tenant, actor=request.user, target=invitation, request=request
    )
    _send(invitation, token)
    return invitation


def create_owner_invitation(tenant, *, email: str, full_name: str, send: bool = False) -> str:
    """A new wholesaler's first owner (create_tenant command, or "Set up account" in the
    Django admin). Returns the link; with send=True it's also emailed to them, after the
    database commit."""
    invitation = Invitation(
        tenant=tenant, email=normalise_email(email), role=Role.TENANT_OWNER, full_name=full_name
    )
    token = _issue(invitation)
    invitation.save()
    if send:
        _send(invitation, token)
    return invite_link(tenant, token)


def _check_can_manage(request, invitation: Invitation) -> None:
    from .selectors import current_membership

    membership = current_membership(request)
    if invitation.role in ADMIN_ROLES and membership.role != Role.TENANT_OWNER:
        raise OwnerOnly()


@transaction.atomic
def resend(request, invitation: Invitation) -> Invitation:
    _check_can_manage(request, invitation)
    if invitation.accepted_at or invitation.revoked_at:
        raise InvitationInvalid("This invitation was already used or cancelled.")
    token = _issue(invitation)  # the old link stops working
    invitation.save(update_fields=["token_hash", "expires_at", "updated_at"])
    audit.record(
        "invitation.resent",
        tenant=invitation.tenant,
        actor=request.user,
        target=invitation,
        request=request,
    )
    _send(invitation, token)
    return invitation


@transaction.atomic
def revoke(request, invitation: Invitation) -> Invitation:
    _check_can_manage(request, invitation)
    if invitation.accepted_at is None and invitation.revoked_at is None:
        invitation.revoked_at = timezone.now()
        invitation.save(update_fields=["revoked_at", "updated_at"])
        audit.record(
            "invitation.revoked",
            tenant=invitation.tenant,
            actor=request.user,
            target=invitation,
            request=request,
        )
    return invitation


def find_open(tenant, token: str) -> Invitation:
    invitation = (
        Invitation.objects.for_tenant(tenant)
        .select_related("customer", "tenant")
        .filter(token_hash=_hash(token or ""))
        .first()
    )
    if invitation is None or not invitation.is_open:
        raise InvitationInvalid()
    return invitation


@transaction.atomic
def accept(request, *, token: str, password: str = "", full_name: str = "") -> User:
    tenant = request.tenant
    invitation = find_open(tenant, token)
    invitation = Invitation.objects.select_for_update().get(pk=invitation.pk)  # one winner
    if not invitation.is_open:
        raise InvitationInvalid()

    user = User.objects.select_for_update().filter(email=invitation.email).first()
    signed_in_as_invitee = request.user.is_authenticated and request.user.pk == getattr(
        user, "pk", None
    )
    if user is None:
        user = User(email=invitation.email, full_name=full_name or invitation.full_name)
        validate_password(password, user=user)
        user.set_password(password)
        user.email_verified_at = timezone.now()
        user.save()
    elif not user.email_verified:
        # Possibly someone squatting on this email; the invite proves the real owner is here.
        validate_password(password, user=user)
        user.set_password(password)
        user.email_verified_at = timezone.now()
        user.save(update_fields=["password", "email_verified_at"])
        sign_out_everywhere(user)
        audit.record("account.claimed_by_invitation", tenant=tenant, actor=user, request=request)
    elif not signed_in_as_invitee and not (password and user.check_password(password)):
        raise NeedsSignIn()
    if not user.is_active:
        raise InvitationInvalid("This login has been switched off. Please contact support.")

    existing = Membership.objects.select_for_update().for_tenant(tenant).filter(user=user).first()
    if existing is not None and existing.is_active:
        raise AlreadyMember()
    if existing is not None:
        # Removed earlier and invited back: switch the old membership on with the new role.
        existing.role, existing.customer, existing.is_active = (
            invitation.role,
            invitation.customer,
            True,
        )
        existing.save(update_fields=["role", "customer", "is_active", "updated_at"])
    else:
        Membership.objects.create(
            tenant=tenant, user=user, role=invitation.role, customer=invitation.customer
        )
    invitation.accepted_at = timezone.now()
    invitation.save(update_fields=["accepted_at", "updated_at"])
    audit.record(
        "invitation.accepted", tenant=tenant, actor=user, target=invitation, request=request
    )
    return user
