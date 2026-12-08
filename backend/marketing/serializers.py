from rest_framework import serializers

from .models import WaitlistEntry


def _single_line(value: str) -> str:
    # Names end up in email subjects and bodies: no line breaks or other control characters.
    if any(ord(c) < 32 or ord(c) == 127 for c in value):
        raise serializers.ValidationError("Please use letters, numbers and punctuation only.")
    return value


CHOOSE = {"invalid_choice": "Please choose one of the options.", "null": "Please choose one."}


class WaitlistSerializer(serializers.Serializer):
    business_name = serializers.CharField(max_length=150, validators=[_single_line])
    contact_name = serializers.CharField(max_length=150, validators=[_single_line])
    email = serializers.EmailField(max_length=254)
    phone = serializers.RegexField(
        r"^[0-9+()\s-]{8,20}$",
        required=False,
        allow_blank=True,
        error_messages={"invalid": "Enter a phone number, e.g. 02 9555 0101."},
    )
    sells = serializers.ChoiceField(choices=WaitlistEntry.Sells.choices, error_messages=CHOOSE)
    customers = serializers.ChoiceField(
        choices=WaitlistEntry.Customers.choices, error_messages=CHOOSE
    )
    plan = serializers.ChoiceField(
        choices=WaitlistEntry.Plan.choices,
        required=False,
        default=WaitlistEntry.Plan.NOT_SURE,
        error_messages=CHOOSE,
    )
    wants_demo = serializers.BooleanField(required=False, default=False)
    message = serializers.CharField(max_length=1000, required=False, allow_blank=True)

    def validate_email(self, value: str) -> str:
        return value.strip().lower()
