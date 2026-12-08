from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from common.richtext import clean

from .models import Tenant
from .validators import LANDING_ABOUT, validate_delivery_areas, validate_delivery_weekdays


class OrderingSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = [
            "default_cutoff_days_before",
            "default_cutoff_time",
            "delivery_weekdays",
            "minimum_order",
            "payment_terms_days",
            "orders_email",
            "holiday_rule",
        ]

    def validate_delivery_weekdays(self, value):
        try:
            validate_delivery_weekdays(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return sorted(value)


LANDING_FIELDS = [
    "landing_eyebrow",
    "landing_headline",
    "landing_intro",
    "landing_about",
    "landing_delivery_areas",
    "landing_phone",
    "landing_email",
]


class LandingSerializer(serializers.ModelSerializer):
    """The public landing page's words. Plain text, except "About you", which is checked rich
    text (common/richtext.py). The page never renders HTML."""

    # Declared here so the tidy-up below runs before the strict check (the model runs the
    # same check again when saving).
    landing_delivery_areas = serializers.JSONField(required=False)
    landing_about = serializers.JSONField(required=False)

    class Meta:
        model = Tenant
        fields = LANDING_FIELDS

    def validate_landing_delivery_areas(self, value):
        # Tidy before the strict model check: trim, and drop rows left completely empty.
        if isinstance(value, list):
            value = [
                (
                    {"area": row["area"].strip(), "days": row["days"].strip()}
                    if isinstance(row, dict)
                    and set(row) == {"area", "days"}
                    and all(isinstance(row[k], str) for k in ("area", "days"))
                    else row
                )
                for row in value
            ]
            value = [
                r for r in value if not (isinstance(r, dict) and r == {"area": "", "days": ""})
            ]
        try:
            validate_delivery_areas(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error
        return value

    def validate_landing_about(self, value):
        try:
            return clean(value, LANDING_ABOUT)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error

    def validate(self, attrs):
        return {k: v.strip() if isinstance(v, str) else v for k, v in attrs.items()}


class BrandingSerializer(serializers.ModelSerializer):
    """The portal's brand colour. Blank = Vendoloop orange.
    TODO(phase2): logo upload, once Cloudinary uploads are set up."""

    class Meta:
        model = Tenant
        fields = ["brand_color"]


class HolidaySerializer(serializers.Serializer):
    id = serializers.IntegerField(read_only=True)
    date = serializers.DateField()
    name = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
