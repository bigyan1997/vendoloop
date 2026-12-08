"""People and café businesses.

- User:       one per person across all of Vendoloop (logs in with email).
- Membership: links a User to one wholesaler with a role.
- Customer:   a café business that buys from one wholesaler. Needs approval to order.
- AuditEvent: who did what, when, from where (approvals, rejections, ...).
"""

from decimal import Decimal

from django.conf import settings
from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from common.models import TenantModel
from common.validators import validate_abn, validate_au_phone, validate_postcode


class UserManager(BaseUserManager):
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("An email address is required.")
        user = self.model(email=normalise_email(email), **extra_fields)
        user.set_password(password)  # None gives an unusable password (e.g. Google-only)
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("email_verified_at", timezone.now())
        return self._create_user(email, password, **extra_fields)

    def get_by_natural_key(self, email):
        return self.get(email=normalise_email(email))


def normalise_email(email: str) -> str:
    """Emails are stored lowercase so Sam@Cafe.com and sam@cafe.com are the same login."""
    return email.strip().lower()


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=20, blank=True, validators=[validate_au_phone])
    email_verified_at = models.DateTimeField(null=True, blank=True)
    # Google's permanent id for this person ("sub"), set the first time they use Google.
    google_sub = models.CharField(max_length=255, unique=True, null=True, blank=True)
    # Platform staff only (Vendoloop's Django admin). Wholesaler roles live on Membership.
    is_staff = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    date_joined = models.DateTimeField(default=timezone.now)
    # Every login token carries this number. Increasing it signs the user out everywhere
    # (password change, password reset, account taken over from an unverified signup).
    token_version = models.PositiveIntegerField(default=0)

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        constraints = [
            models.UniqueConstraint(Lower("email"), name="accounts_user_email_ci_unique"),
        ]

    def __str__(self) -> str:
        return self.email

    def save(self, *args, **kwargs):
        self.email = normalise_email(self.email)
        super().save(*args, **kwargs)

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


class AustralianState(models.TextChoices):
    NSW = "NSW", "New South Wales"
    VIC = "VIC", "Victoria"
    QLD = "QLD", "Queensland"
    WA = "WA", "Western Australia"
    SA = "SA", "South Australia"
    TAS = "TAS", "Tasmania"
    ACT = "ACT", "Australian Capital Territory"
    NT = "NT", "Northern Territory"


class CustomerActivity(TenantModel):
    """A type of business the wholesaler sells to, e.g. Café, Restaurant, Hotel, Coffee cart.
    Each wholesaler makes their own list; a café has at most one."""

    name = models.CharField(max_length=60)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "customer activities"
        constraints = [
            models.UniqueConstraint("tenant", Lower("name"), name="customer_activity_name_unique"),
        ]

    def __str__(self) -> str:
        return self.name


class Customer(TenantModel):
    """A café or restaurant that buys from one wholesaler."""

    class Status(models.TextChoices):
        # Applied with email + password, hasn't clicked the confirmation link yet.
        # The wholesaler doesn't see these.
        UNVERIFIED = "unverified", "Email not confirmed"
        PENDING = "pending", "Waiting for approval"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Not approved"

    business_name = models.CharField(max_length=150)
    abn = models.CharField("ABN", max_length=11, validators=[validate_abn])
    phone = models.CharField(max_length=20, validators=[validate_au_phone])
    street = models.CharField(max_length=200)
    suburb = models.CharField(max_length=100)
    state = models.CharField(max_length=3, choices=AustralianState.choices)
    postcode = models.CharField(max_length=4, validators=[validate_postcode])
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDING)
    decided_at = models.DateTimeField(null=True, blank=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reference_code = models.CharField(
        max_length=30,
        blank=True,
        help_text="The wholesaler's own account code, e.g. from their accounting system.",
    )
    activity = models.ForeignKey(
        CustomerActivity,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="customers",
    )
    ordering_paused = models.BooleanField(
        default=False,
        help_text="On hold: the café can still sign in and browse, but can't place orders.",
    )
    ordering_paused_note = models.CharField(
        max_length=300, blank=True, help_text="Why it's on hold. Only the wholesaler sees this."
    )
    # Who paused it (or last changed the note) and when. Cleared on resume.
    ordering_paused_at = models.DateTimeField(null=True, blank=True)
    ordering_paused_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    # Ordering terms for this customer. Empty = the wholesaler's own setting.
    minimum_order_override = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.00"))],
        help_text="Ex GST, per delivery date. Empty = the wholesaler's minimum; 0 = none.",
    )
    payment_terms_days_override = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MaxValueValidator(90)],
        help_text="Days to pay after delivery. Empty = the wholesaler's terms.",
    )

    class Meta:
        ordering = ["business_name"]
        indexes = [models.Index(fields=["tenant", "status"])]
        constraints = [
            # Optional, but two cafés of one wholesaler can't share a code.
            models.UniqueConstraint(
                "tenant",
                Lower("reference_code"),
                condition=~models.Q(reference_code=""),
                name="customer_reference_code_unique",
            ),
        ]

    def __str__(self) -> str:
        return self.business_name

    @property
    def can_order(self) -> bool:
        return self.status == self.Status.APPROVED


class Role(models.TextChoices):
    TENANT_OWNER = "tenant_owner", "Owner"
    TENANT_STAFF = "tenant_staff", "Staff"
    CUSTOMER_USER = "customer_user", "Café user"
    # TODO(later): SALES_REP, DRIVER


ADMIN_ROLES = (Role.TENANT_OWNER, Role.TENANT_STAFF)


class Membership(TenantModel):
    """A person's access to one wholesaler. Café users are also linked to their Customer."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(max_length=20, choices=Role.choices)
    customer = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True, blank=True, related_name="memberships"
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "user"], name="one_membership_per_tenant"),
            # Café users must have a Customer; wholesaler staff must not.
            models.CheckConstraint(
                condition=(
                    models.Q(role=Role.CUSTOMER_USER, customer__isnull=False)
                    | (~models.Q(role=Role.CUSTOMER_USER) & models.Q(customer__isnull=True))
                ),
                name="customer_only_for_cafe_users",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.tenant} ({self.get_role_display()})"

    @property
    def is_admin(self) -> bool:
        return self.role in ADMIN_ROLES


class Invitation(TenantModel):
    """A one-time link that gives someone access to a wholesaler.

    - Café invite: the wholesaler adds a café directly (already approved) and invites its contact.
    - Staff/owner invite: a new member of the wholesaler's team.
    Only a SHA-256 hash of the link's token is stored, so a database leak can't be used to
    accept invitations. Links expire after 7 days and work once.
    """

    email = models.EmailField()
    role = models.CharField(max_length=20, choices=Role.choices)
    customer = models.ForeignKey(
        Customer, on_delete=models.CASCADE, null=True, blank=True, related_name="invitations"
    )
    full_name = models.CharField(max_length=150, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(role=Role.CUSTOMER_USER, customer__isnull=False)
                    | (~models.Q(role=Role.CUSTOMER_USER) & models.Q(customer__isnull=True))
                ),
                name="invitation_customer_only_for_cafe_users",
            ),
        ]

    def __str__(self) -> str:
        return f"Invitation for {self.email} to {self.tenant}"

    @property
    def is_open(self) -> bool:
        return (
            self.accepted_at is None
            and self.revoked_at is None
            and self.expires_at > timezone.now()
        )


class TwoFactorDevice(models.Model):
    """A person's authenticator app. The shared secret is stored encrypted."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="two_factor_device"
    )
    secret_encrypted = models.TextField()
    confirmed_at = models.DateTimeField(null=True, blank=True)  # set once a code is entered
    last_step = models.BigIntegerField(default=0)  # stops the same code being used twice
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"Authenticator for {self.user}"


class BackupCode(models.Model):
    """One-time codes for when the phone is lost. Only a SHA-256 hash is stored."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="backup_codes"
    )
    code_hash = models.CharField(max_length=64)
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"Backup code for {self.user}"


class LoginSession(models.Model):
    """One signed-in device/browser. Refresh tokens carry its id ("sid").

    Revoking a session stops its refresh token working, so it is signed out within
    the access-token lifetime (10 minutes). Signing out everywhere is immediate.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="login_sessions"
    )
    tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.CASCADE, null=True, blank=True, related_name="+"
    )
    # SHA-256 of the random device cookie, so a database leak doesn't reveal the cookie.
    device_id_hash = models.CharField(max_length=64, db_index=True)
    user_agent = models.CharField(max_length=300, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-last_used_at"]

    def __str__(self) -> str:
        return f"{self.user} on {self.user_agent[:40]}"

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None


class AuditEvent(models.Model):
    """Append-only record of important actions. Never edited or deleted by the app."""

    tenant = models.ForeignKey(
        "tenants.Tenant", on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    action = models.CharField(max_length=50)  # e.g. "customer.approved"
    target_type = models.CharField(max_length=50, blank=True)
    target_id = models.CharField(max_length=50, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["tenant", "-created_at"])]

    def __str__(self) -> str:
        return f"{self.created_at:%d/%m/%Y %H:%M} {self.action}"


class ViewAsSession(TenantModel):
    """A staff member seeing the ordering site as one customer ("view as customer"), e.g. to
    order for them when they phone. It is not a login as the customer: the staff member stays
    signed in as themselves, and the pass only works together with their own login, for one
    customer, for a short time. Ordering endpoints record the staff member as "placed by"."""

    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="view_as_sessions"
    )
    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="+")
    token_hash = models.CharField(max_length=64, unique=True)  # sha256; the token isn't stored
    expires_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.staff} as {self.customer}"
