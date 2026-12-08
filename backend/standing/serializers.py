from rest_framework import serializers

from orders.serializers import LineInSerializer

from .models import MAX_LINES, StandingOrder
from .selectors import WEEKDAYS


class StandingInSerializer(serializers.Serializer):
    weekday = serializers.IntegerField(min_value=0, max_value=6, required=False)
    lines = LineInSerializer(many=True, max_length=MAX_LINES)
    reference = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class StandingOrderSerializer(serializers.ModelSerializer):
    weekday_name = serializers.SerializerMethodField()
    active = serializers.BooleanField(source="is_active")
    lines = serializers.SerializerMethodField()
    upcoming = serializers.SerializerMethodField()

    class Meta:
        model = StandingOrder
        fields = [
            "id", "weekday", "weekday_name", "active", "paused_at", "reference", "note",
            "lines", "upcoming",
        ]  # fmt: skip

    def get_weekday_name(self, so) -> str:
        return WEEKDAYS[so.weekday]

    def get_lines(self, so) -> list:
        orderable = self.context.get("orderable", set())
        return [
            {
                "variant": line.variant_id,
                "options": line.options,
                "quantity": line.quantity,
                "product_name": line.variant.product.name,
                "variant_name": line.variant.name,
                "sku": line.variant.sku,
                "available": line.variant_id in orderable,
            }
            for line in so.lines.all()
        ]

    def get_upcoming(self, so) -> list:
        """The orders already made from it (next 14 days), for "this week only" changes."""
        return [
            {
                "number": o.number,
                "delivery_date": o.delivery_date.isoformat(),
                "status": o.shown_status,
                "total": str(o.total),
            }
            for o in self.context.get("upcoming", {}).get(so.pk, [])
        ]
