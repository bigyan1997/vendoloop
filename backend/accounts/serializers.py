from rest_framework import serializers

from .models import Membership


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)
    turnstile_token = serializers.CharField(max_length=4096)


def me_data(user, membership: Membership | None, view_as_session=None) -> dict:
    from . import two_factor

    customer = membership.customer if membership and membership.customer_id else None
    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "email_verified": user.email_verified,
            "has_password": user.has_usable_password(),
        },
        "two_factor": {
            "enabled": two_factor.is_enabled(user),
            "required": two_factor.is_required(user),
        },
        "membership": (
            {
                "role": membership.role,
                "customer": (
                    {
                        "id": customer.id,
                        "business_name": customer.business_name,
                        "status": customer.status,
                        "can_order": customer.can_order,
                        "ordering_paused": customer.ordering_paused,
                    }
                    if customer
                    else None
                ),
            }
            if membership
            else None
        ),
        # Set while a staff member is viewing the site as one of their customers.
        "viewing_as": (
            {
                "customer": {
                    "id": view_as_session.customer.id,
                    "business_name": view_as_session.customer.business_name,
                    "status": view_as_session.customer.status,
                    "can_order": view_as_session.customer.can_order,
                    "ordering_paused": view_as_session.customer.ordering_paused,
                },
                "expires_at": view_as_session.expires_at,
            }
            if view_as_session is not None
            else None
        ),
    }


# --- Signup / applications -------------------------------------------------------------------

from django.contrib.auth.password_validation import validate_password  # noqa: E402
from django.core.exceptions import ValidationError as DjangoValidationError  # noqa: E402

from common.validators import (  # noqa: E402
    normalise_abn,
    validate_abn,
    validate_au_phone,
    validate_postcode,
)

from .models import AustralianState, Customer, User  # noqa: E402


def _django_validator(func):
    def run(value):
        try:
            func(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error

    return run


class BusinessSerializer(serializers.Serializer):
    business_name = serializers.CharField(max_length=150)
    abn = serializers.CharField(max_length=20)
    phone = serializers.CharField(max_length=20, validators=[_django_validator(validate_au_phone)])
    street = serializers.CharField(max_length=200)
    suburb = serializers.CharField(max_length=100)
    state = serializers.ChoiceField(choices=AustralianState.choices)
    postcode = serializers.CharField(
        max_length=4, validators=[_django_validator(validate_postcode)]
    )

    def validate_abn(self, value):
        value = normalise_abn(value)  # people type "51 824 753 556" or "51-824-753-556"
        _django_validator(validate_abn)(value)
        return value


class SignupSerializer(BusinessSerializer):
    contact_name = serializers.CharField(max_length=150)
    email = serializers.EmailField(max_length=254)
    password = serializers.CharField(max_length=256, trim_whitespace=False)

    def validate(self, attrs):
        candidate = User(email=attrs["email"].lower(), full_name=attrs["contact_name"])
        try:
            validate_password(attrs["password"], user=candidate)
        except DjangoValidationError as error:
            raise serializers.ValidationError({"password": error.messages}) from error
        return attrs


class EmailOnlySerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class TokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=1000)


class CustomerAdminSerializer(serializers.ModelSerializer):
    """What the wholesaler sees in the approval queue."""

    contacts = serializers.SerializerMethodField()
    decided_by = serializers.SerializerMethodField()
    ordering_paused_by = serializers.SerializerMethodField()
    activity_name = serializers.CharField(source="activity.name", default=None)
    last_signed_in_at = serializers.DateTimeField(default=None)

    class Meta:
        model = Customer
        fields = [
            "id", "business_name", "abn", "phone", "street", "suburb", "state", "postcode",
            "status", "created_at", "decided_at", "decided_by", "contacts",
            "reference_code", "activity", "activity_name", "ordering_paused",
            "ordering_paused_note", "ordering_paused_by", "ordering_paused_at",
            "last_signed_in_at", "minimum_order_override", "payment_terms_days_override",
        ]  # fmt: skip

    def get_contacts(self, customer):
        return [
            {"full_name": m.user.full_name, "email": m.user.email, "phone": m.user.phone}
            for m in customer.memberships.all()
        ]

    def get_decided_by(self, customer):
        return customer.decided_by.full_name if customer.decided_by else None

    def get_ordering_paused_by(self, customer):
        """The team member's name (email if they have none). None if their login is gone."""
        user = customer.ordering_paused_by
        return (user.full_name or user.email) if user else None


# --- Invitations ------------------------------------------------------------------------------

from .models import Invitation  # noqa: E402


class _TenantActivityField(serializers.PrimaryKeyRelatedField):
    """Only this wholesaler's café types; another wholesaler's id looks like it doesn't exist."""

    def get_queryset(self):
        from .models import CustomerActivity

        return CustomerActivity.objects.for_tenant(self.context["tenant"])


class AdminCustomerSerializer(BusinessSerializer):
    """What the wholesaler can set on a café (approval goes through approve/reject)."""

    reference_code = serializers.CharField(max_length=30, required=False, allow_blank=True)
    activity = _TenantActivityField(required=False, allow_null=True)
    # Empty (null) = use the wholesaler's own setting.
    minimum_order_override = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    payment_terms_days_override = serializers.IntegerField(
        min_value=0, max_value=90, required=False, allow_null=True
    )

    def validate_reference_code(self, value):
        return value.strip()


class AddCustomerSerializer(AdminCustomerSerializer):
    contact_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    contact_email = serializers.EmailField(max_length=254, required=False, allow_blank=True)
    send_invite = serializers.BooleanField(default=True)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs["send_invite"] and not attrs.get("contact_email"):
            raise serializers.ValidationError(
                {"contact_email": "Enter the email to send the invitation to."}
            )
        return attrs


class SendResetSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)


class OrderingHoldSerializer(serializers.Serializer):
    paused = serializers.BooleanField()
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ActivitySerializer(serializers.Serializer):
    name = serializers.CharField(max_length=60)


class InviteContactSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")


class InviteStaffSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    full_name = serializers.CharField(max_length=150)


class AcceptInvitationSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=200)
    password = serializers.CharField(
        max_length=256, trim_whitespace=False, required=False, allow_blank=True
    )
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)


class InvitationSerializer(serializers.ModelSerializer):
    business_name = serializers.CharField(source="customer.business_name", default=None)
    invited_by = serializers.CharField(source="invited_by.full_name", default=None)

    class Meta:
        model = Invitation
        fields = [
            "id", "email", "full_name", "role", "business_name", "invited_by",
            "created_at", "expires_at",
        ]  # fmt: skip


# --- Passwords --------------------------------------------------------------------------------


class ResetConfirmSerializer(serializers.Serializer):
    uid = serializers.CharField(max_length=64)
    token = serializers.CharField(max_length=128)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(max_length=256, trim_whitespace=False)
    new_password = serializers.CharField(max_length=256, trim_whitespace=False)


# --- Two-factor and sessions ------------------------------------------------------------------


class CodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=20)


class ChallengeSerializer(serializers.Serializer):
    challenge = serializers.CharField(max_length=200)
    code = serializers.CharField(max_length=20)


class DisableTwoFactorSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=20)
    password = serializers.CharField(
        max_length=256, trim_whitespace=False, required=False, allow_blank=True
    )
