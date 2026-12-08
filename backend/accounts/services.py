"""Writes and business actions. Other apps may call these."""

from django.contrib.auth import authenticate
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import update_last_login
from django.core import signing
from django.db import transaction
from django.utils import timezone

from common.errors import DomainError
from tenants.entitlements import require_within_limit
from tenants.models import Tenant
from tenants.selectors import tenant_url

from . import audit, emails
from .models import Customer, CustomerActivity, LoginSession, Membership, Role, User
from .selectors import admin_memberships, get_membership
from .sessions import is_known_device, sign_out_everywhere, start_session

VERIFY_SALT = "accounts.verify-email"
VERIFY_MAX_AGE = 60 * 60 * 24 * 3  # 3 days


class InvalidCredentials(DomainError):
    status_code = 401
    code = "invalid_credentials"
    # Same message whether the email exists or not, so it can't be used to find accounts.
    default_message = "Email or password is incorrect."


class EmailNotVerified(DomainError):
    status_code = 403
    code = "email_not_verified"
    default_message = "Please confirm your email address first. Check your inbox for the link."


def check_password_login(request, *, email: str, password: str) -> User:
    """Check email + password. Raises InvalidCredentials / EmailNotVerified.
    Signing in happens next (finish_login), possibly after a two-factor code."""
    tenant = request.tenant
    # Django's backend also runs the password hasher for unknown emails, so the response
    # takes the same time either way (no timing leak).
    user = authenticate(request, email=email, password=password)
    if user is None:
        audit.record("login.failed", tenant=tenant, request=request, email=email.strip().lower())
        raise InvalidCredentials()
    if not user.email_verified:
        raise EmailNotVerified()
    return user


def finish_login(request, user, *, device_id: str, method: str) -> tuple[User, LoginSession]:
    """Start a session after the person has proved who they are (password or Google)."""
    tenant = request.tenant
    known_device = is_known_device(user, device_id)
    had_sessions = user.login_sessions.exists()
    session = start_session(
        user,
        tenant,
        device_id=device_id,
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
        ip=audit.client_ip(request),
    )
    update_last_login(None, user)
    audit.record(
        "login.succeeded",
        tenant=tenant,
        actor=user,
        target=session,
        request=request,
        method=method,
    )
    if had_sessions and not known_device:
        emails.new_sign_in(user, session, site_name=tenant.name if tenant else "Vendoloop")
    return user, session


# --- Café applications ----------------------------------------------------------------------


class AlreadyApplied(DomainError):
    code = "already_applied"
    default_message = "You already have an account or application with this wholesaler."


class ApplicationRejected(DomainError):
    status_code = 403
    code = "application_rejected"
    default_message = (
        "This wholesaler didn't approve your application. Please contact them directly."
    )


class InvalidLink(DomainError):
    code = "invalid_link"
    default_message = "This link is invalid or has expired. Please request a new one."


class NotPending(DomainError):
    code = "not_pending"
    default_message = "Only applications waiting for approval can be approved or rejected."


BUSINESS_FIELDS = ("business_name", "abn", "phone", "street", "suburb", "state", "postcode")


def _new_customer(tenant, user, business: dict, status: str) -> Customer:
    customer = Customer(tenant=tenant, status=status, **{f: business[f] for f in BUSINESS_FIELDS})
    customer.full_clean()
    customer.save()
    Membership.objects.create(tenant=tenant, user=user, role=Role.CUSTOMER_USER, customer=customer)
    return customer


def verification_link(user, tenant) -> str:
    token = signing.dumps({"u": user.pk, "e": user.email}, salt=VERIFY_SALT)
    # In the #fragment, so the token never reaches server logs or Referer headers.
    return tenant_url(tenant, f"/verify-email#token={token}")


@transaction.atomic
def sign_up(request, *, email: str, password: str, contact_name: str, **business) -> None:
    """A new café applies with email + password. Always looks the same to the caller.

    - New email: create the login (unconfirmed), the café (status "unverified") and the
      membership, then email a confirmation link.
    - Email already has a login: change nothing; email the owner "you already have a login,
      sign in to apply". Saying anything else on screen would reveal who has an account.
    """
    tenant = request.tenant
    email = email.strip().lower()
    existing = User.objects.filter(email=email).first()
    if existing is not None:
        make_password(password)  # same work as the new-user path, so timing reveals nothing
        transaction.on_commit(
            lambda: emails.already_have_account(email, tenant, tenant_url(tenant, "/login"))
        )
        audit.record("signup.existing_email", tenant=tenant, request=request)
        return

    user = User.objects.create_user(
        email, password, full_name=contact_name, phone=business.get("phone", "")
    )
    customer = _new_customer(tenant, user, business, Customer.Status.UNVERIFIED)
    audit.record("signup.created", tenant=tenant, actor=user, target=customer, request=request)
    link = verification_link(user, tenant)
    transaction.on_commit(lambda: emails.verify_email(user, tenant, link))


def resend_verification(request, *, email: str) -> None:
    """Always looks the same to the caller. Only unconfirmed logins get a new link."""
    user = User.objects.filter(email=email.strip().lower(), email_verified_at=None).first()
    if user is None or request.tenant is None:
        return
    emails.verify_email(user, request.tenant, verification_link(user, request.tenant))


@transaction.atomic
def confirm_email(request, *, token: str) -> User:
    try:
        data = signing.loads(token, salt=VERIFY_SALT, max_age=VERIFY_MAX_AGE)
    except signing.BadSignature as error:
        raise InvalidLink() from error
    user = User.objects.select_for_update().filter(pk=data.get("u"), is_active=True).first()
    if user is None or user.email != data.get("e"):
        raise InvalidLink()
    if user.email_verified:
        return user  # clicking the link twice is fine

    user.email_verified_at = timezone.now()
    user.save(update_fields=["email_verified_at"])
    audit.record("email.verified", tenant=request.tenant, actor=user, request=request)
    _release_unverified_applications(user)
    return user


def _release_unverified_applications(user) -> None:
    """Applications waiting on email confirmation now go to the wholesalers."""
    for customer in Customer.objects.filter(
        memberships__user=user, status=Customer.Status.UNVERIFIED
    ).select_related("tenant"):
        customer.status = Customer.Status.PENDING
        customer.save(update_fields=["status", "updated_at"])
        transaction.on_commit(lambda c=customer: _notify_admins_of_application(c))


def apply_as_existing_user(request, **business) -> Customer:
    """A signed-in person (e.g. already ordering from another wholesaler) applies here."""
    tenant, user = request.tenant, request.user
    membership = get_membership(user, tenant)
    if membership is None and Membership.objects.for_tenant(tenant).filter(user=user).exists():
        raise AlreadyApplied()  # an inactive membership: the wholesaler switched it off
    if membership is not None:
        if membership.customer and membership.customer.status == Customer.Status.REJECTED:
            raise ApplicationRejected()
        raise AlreadyApplied()
    with transaction.atomic():
        customer = _new_customer(tenant, user, business, Customer.Status.PENDING)
        audit.record(
            "application.created", tenant=tenant, actor=user, target=customer, request=request
        )
        transaction.on_commit(lambda: _notify_admins_of_application(customer))
    return customer


def _notify_admins_of_application(customer: Customer) -> None:
    admins = [m.user.email for m in admin_memberships(customer.tenant)]
    emails.application_received(
        admins, customer, tenant_url(customer.tenant, f"/admin/cafes/{customer.pk}")
    )


# --- Approval queue ---------------------------------------------------------------------------


@transaction.atomic
def approve_customer(request, customer: Customer) -> Customer:
    # Lock the wholesaler row so two approvals at once can't both squeeze under the limit.
    tenant = Tenant.objects.select_for_update().get(pk=customer.tenant_id)
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    if customer.status != Customer.Status.PENDING:
        raise NotPending()
    approved = Customer.objects.for_tenant(tenant).filter(status=Customer.Status.APPROVED).count()
    require_within_limit(tenant, "customers", approved + 1)
    return _decide(request, customer, Customer.Status.APPROVED)


@transaction.atomic
def reject_customer(request, customer: Customer) -> Customer:
    customer = Customer.objects.select_for_update().get(pk=customer.pk)
    if customer.status != Customer.Status.PENDING:
        raise NotPending()
    return _decide(request, customer, Customer.Status.REJECTED)


def _decide(request, customer: Customer, status: str) -> Customer:
    customer.status = status
    customer.decided_at = timezone.now()
    customer.decided_by = request.user
    customer.save(update_fields=["status", "decided_at", "decided_by", "updated_at"])
    audit.record(
        f"customer.{status}",
        tenant=customer.tenant,
        actor=request.user,
        target=customer,
        request=request,
    )
    recipients = list(
        customer.memberships.filter(is_active=True).values_list("user__email", flat=True)
    )
    link = tenant_url(customer.tenant, "/")
    transaction.on_commit(lambda: emails.application_decided(recipients, customer, link))
    return customer


# --- Continue with Google ---------------------------------------------------------------------


class AccountDisabled(DomainError):
    status_code = 403
    code = "account_disabled"
    default_message = "This account has been switched off. Please contact support."


@transaction.atomic
def user_from_google(request, claims: dict) -> User:
    """Find or create the login for a Google identity (email already verified by Google).

    1. Known Google id → that user.
    2. A login with the same email:
       - confirmed: link Google to it.
       - NOT confirmed: someone may have signed up with this person's email to squat on it.
         Google proves the real owner is here, so remove that password, sign out every
         session, and hand the account to them.
    3. Otherwise create a new login with no password.
    """
    sub, email = claims["sub"], claims["email"].strip().lower()
    user = User.objects.select_for_update().filter(google_sub=sub).first()
    if user is None:
        user = User.objects.select_for_update().filter(email=email).first()
        if user is None:
            user = User.objects.create_user(
                email,
                None,
                full_name=(claims.get("name") or email.split("@")[0])[:150],
                google_sub=sub,
                email_verified_at=timezone.now(),
            )
            audit.record("signup.google", tenant=request.tenant, actor=user, request=request)
            return user
        if not user.email_verified:
            user.set_unusable_password()
            user.email_verified_at = timezone.now()
            user.google_sub = sub
            user.save(update_fields=["password", "email_verified_at", "google_sub"])
            sign_out_everywhere(user)
            audit.record("account.claimed_by_google", actor=user, request=request)
            _release_unverified_applications(user)
        else:
            user.google_sub = sub
            user.save(update_fields=["google_sub"])
            audit.record("account.google_linked", actor=user, request=request)
    if not user.is_active:
        raise AccountDisabled()
    return user


# --- Wholesaler admin: café details and team --------------------------------------------------


class DuplicateReferenceCode(DomainError):
    code = "duplicate_reference_code"
    default_message = "Another customer already has that reference code."


def check_reference_code_free(tenant, code: str, *, exclude: Customer | None = None) -> None:
    """Reference codes are optional, but unique (ignoring case) within one wholesaler."""
    if not code:
        return
    others = Customer.objects.for_tenant(tenant).filter(reference_code__iexact=code)
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    if others.exists():
        raise DuplicateReferenceCode()


ADMIN_DETAIL_FIELDS = (
    *BUSINESS_FIELDS,
    "reference_code",
    "activity",
    "minimum_order_override",
    "payment_terms_days_override",
)


def _audit_value(value):
    return value.pk if isinstance(value, CustomerActivity) else value


def update_customer_details(request, customer: Customer, data: dict) -> Customer:
    """The wholesaler corrects a café's details: business details, reference code, type."""
    data = {k: v for k, v in data.items() if k in ADMIN_DETAIL_FIELDS}
    if "activity" in data and data["activity"] is not None:
        # The serializer only accepts this wholesaler's types; this is the second lock on the
        # door. A real check, not an assert: asserts are skipped when Python runs with -O.
        if data["activity"].tenant_id != customer.tenant_id:
            raise ValueError("Cross-tenant relation refused.")
    changes = {
        k: [_audit_value(getattr(customer, k)), _audit_value(v)]
        for k, v in data.items()
        if getattr(customer, k) != v
    }
    if not changes:
        return customer
    if "reference_code" in changes:
        check_reference_code_free(customer.tenant, data["reference_code"], exclude=customer)
    for field, value in data.items():
        setattr(customer, field, value)
    customer.full_clean()
    customer.save(update_fields=[*data, "updated_at"])
    audit.record(
        "customer.updated",
        tenant=customer.tenant,
        actor=request.user,
        target=customer,
        request=request,
        changes=changes,
    )
    return customer


def set_ordering_hold(request, customer: Customer, *, paused: bool, note: str = "") -> Customer:
    """Pause or resume ordering for one café. Paused cafés still sign in and browse."""
    note = note.strip() if paused else ""
    if customer.ordering_paused == paused and customer.ordering_paused_note == note:
        return customer
    customer.ordering_paused = paused
    customer.ordering_paused_note = note
    # The person who wrote the note is shown next to it, so record who and when.
    customer.ordering_paused_by = request.user if paused else None
    customer.ordering_paused_at = timezone.now() if paused else None
    customer.full_clean()
    customer.save(
        update_fields=[
            "ordering_paused",
            "ordering_paused_note",
            "ordering_paused_by",
            "ordering_paused_at",
            "updated_at",
        ]
    )
    audit.record(
        "customer.ordering_paused" if paused else "customer.ordering_resumed",
        tenant=customer.tenant,
        actor=request.user,
        target=customer,
        request=request,
        note=note,
    )
    return customer


class NotApprovedToOrder(DomainError):
    status_code = 403
    code = "not_approved"
    default_message = "This account isn't approved to order yet."


class OrderingPaused(DomainError):
    status_code = 403
    code = "ordering_paused"
    default_message = "Ordering is paused on this account. Please contact your supplier."


def ensure_can_place_orders(customer: Customer) -> None:
    """For the orders module: call before creating or changing an order for a café.
    The rule lives here, in the service layer, never only in the UI."""
    if not customer.can_order:
        raise NotApprovedToOrder()
    if customer.ordering_paused:
        raise OrderingPaused()


# --- Café types (activities) -------------------------------------------------------------------


class DuplicateActivity(DomainError):
    code = "duplicate_name"
    default_message = "You already have a customer type with that name."


class ActivityInUse(DomainError):
    code = "activity_in_use"
    default_message = "Some customers have this type. Change their type before deleting it."


def _check_activity_name_free(tenant, name: str, exclude=None) -> None:
    others = CustomerActivity.objects.for_tenant(tenant).filter(name__iexact=name)
    if exclude is not None:
        others = others.exclude(pk=exclude.pk)
    if others.exists():
        raise DuplicateActivity()


def create_activity(request, tenant, *, name: str) -> CustomerActivity:
    name = name.strip()
    _check_activity_name_free(tenant, name)
    activity = CustomerActivity(tenant=tenant, name=name)
    activity.full_clean()
    activity.save()
    audit.record(
        "customer_activity.created", tenant=tenant, actor=request.user, target=activity,
        request=request, name=name,
    )  # fmt: skip
    return activity


def rename_activity(request, activity: CustomerActivity, *, name: str) -> CustomerActivity:
    name = name.strip()
    if name == activity.name:
        return activity
    _check_activity_name_free(activity.tenant, name, exclude=activity)
    old, activity.name = activity.name, name
    activity.full_clean()
    activity.save(update_fields=["name", "updated_at"])
    audit.record(
        "customer_activity.renamed", tenant=activity.tenant, actor=request.user,
        target=activity, request=request, changes={"name": [old, name]},
    )  # fmt: skip
    return activity


def delete_activity(request, activity: CustomerActivity) -> None:
    if Customer.objects.for_tenant(activity.tenant).filter(activity=activity).exists():
        raise ActivityInUse()
    audit.record(
        "customer_activity.deleted", tenant=activity.tenant, actor=request.user,
        target=activity, request=request, name=activity.name,
    )  # fmt: skip
    activity.delete()


class CannotRemoveSelf(DomainError):
    code = "cannot_remove_self"
    default_message = "You can't remove yourself from the team."


@transaction.atomic
def remove_team_member(request, membership: Membership) -> Membership:
    """Switch off an owner's or staff member's access to this wholesaler. Nothing is deleted
    (the audit log keeps their actions), and they can be invited again later.

    Every admin request checks the membership is active, so access stops on their next click.
    Their sign-ins on this wholesaler's site are ended too.
    """
    membership = Membership.objects.select_for_update().get(pk=membership.pk)
    if membership.user_id == request.user.pk:
        raise CannotRemoveSelf()
    if not membership.is_active or not membership.is_admin:
        return membership
    membership.is_active = False
    membership.save(update_fields=["is_active", "updated_at"])
    LoginSession.objects.filter(
        user_id=membership.user_id, tenant_id=membership.tenant_id, revoked_at__isnull=True
    ).update(revoked_at=timezone.now())
    audit.record(
        "team.member_removed",
        tenant=membership.tenant,
        actor=request.user,
        target=membership,
        request=request,
        email=membership.user.email,
        role=membership.role,
    )
    return membership
