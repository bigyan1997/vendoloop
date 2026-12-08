from rest_framework import serializers

from catalog.options import MAX_CHOICE, MAX_NAME, MAX_OPTIONS

from .models import MAX_QUANTITY, Order, OrderLine
from .selectors import same_delivery


class OptionsField(serializers.DictField):
    """{"Cut": "Thin 14mm"}: checked against the product in the services."""

    def __init__(self, **kwargs):
        super().__init__(
            child=serializers.CharField(max_length=MAX_CHOICE),
            required=False,
            default=dict,
            **kwargs,
        )

    def to_internal_value(self, data):
        value = super().to_internal_value(data)
        if len(value) > MAX_OPTIONS or any(len(k) > MAX_NAME for k in value):
            raise serializers.ValidationError("Too many options.")
        return value


class LineInSerializer(serializers.Serializer):
    variant = serializers.IntegerField(min_value=1)
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY)
    options = OptionsField()


class QuoteInSerializer(serializers.Serializer):
    delivery_date = serializers.DateField()
    lines = LineInSerializer(many=True, max_length=200)


class PlaceOrderSerializer(QuoteInSerializer):
    reference = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    lines = LineInSerializer(many=True, min_length=1, max_length=200)


class QuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=MAX_QUANTITY)


class CancelSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=300)


class LineSerializer(serializers.ModelSerializer):
    can_change = serializers.SerializerMethodField()

    class Meta:
        model = OrderLine
        fields = [
            "id", "variant", "sku", "product_name", "variant_name", "options", "unit", "pack_size",
            "quantity", "unit_price", "gst_applicable", "line_total", "line_gst", "lock_at",
            "changed_after_cutoff", "removed_at", "late_removal", "can_change",
        ]  # fmt: skip

    def get_can_change(self, line) -> bool:
        """Can the customer still change this line (before its cutoff, order open)?"""
        from common.time import sydney_now

        order = self.context.get("order")
        return bool(
            order is not None
            and order.is_open
            and line.removed_at is None
            and line.lock_at > sydney_now()
            and not order.customer.ordering_paused
        )


class OrderListSerializer(serializers.ModelSerializer):
    status = serializers.CharField(source="shown_status")
    customer_name = serializers.CharField(source="customer.business_name")
    line_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id", "number", "customer", "customer_name", "delivery_date", "status", "reference",
            "subtotal", "gst", "total", "line_count", "placed_by_name", "placed_by_staff",
            "created_at", "locks_at", "standing_order", "scheduled_for", "below_minimum",
        ]  # fmt: skip

    def get_line_count(self, order) -> int:
        return len(order.active_lines)


class OrderSerializer(OrderListSerializer):
    lines = serializers.SerializerMethodField()
    removed_lines = serializers.SerializerMethodField()
    same_delivery = serializers.SerializerMethodField()
    cancelled_by = serializers.SerializerMethodField()
    delivered_by = serializers.SerializerMethodField()
    skip_until = serializers.SerializerMethodField()

    class Meta(OrderListSerializer.Meta):
        fields = [
            *OrderListSerializer.Meta.fields,
            "note", "payment_terms_days", "lines", "removed_lines", "same_delivery",
            "cancelled_at", "cancelled_by", "cancel_reason", "delivered_at", "delivered_by",
            "skip_until",
        ]  # fmt: skip

    def get_skip_until(self, order) -> str | None:
        """A regular order's delivery can be skipped by the customer until this moment (its
        first cutoff). None for other orders and closed ones."""
        if order.standing_order_id is None or not order.is_open:
            return None
        return order.earliest_lock.isoformat()

    def _lines(self, order, lines):
        return LineSerializer(lines, many=True, context={"order": order}).data

    def get_lines(self, order):
        return self._lines(order, order.active_lines)

    def get_removed_lines(self, order):
        return self._lines(order, order.removed_lines)

    def get_same_delivery(self, order):
        return [
            {"number": o.number, "status": o.shown_status, "total": str(o.total)}
            for o in same_delivery(order)
        ]

    def get_cancelled_by(self, order):
        from accounts.selectors import person_name

        return person_name(order.cancelled_by) if order.cancelled_by else None

    def get_delivered_by(self, order):
        from accounts.selectors import person_name

        return person_name(order.delivered_by) if order.delivered_by else None


class QuoteSerializer(serializers.Serializer):
    """A priced cart: lines with prices and problems, totals, and the minimum for the date."""

    def to_representation(self, q):
        return {
            "delivery_date": q.delivery_date.isoformat(),
            "lines": [
                {
                    "variant": line.variant_id,
                    "options": dict(line.options),
                    "quantity": line.quantity,
                    "unit_price": str(line.unit_price),
                    "line_total": str(line.line_total),
                    "line_gst": str(line.line_gst),
                    "lock_at": line.lock_at.isoformat() if line.lock_at else None,
                    "problem": line.problem,
                }
                for line in q.lines
            ],
            "subtotal": str(q.subtotal),
            "gst": str(q.gst),
            "total": str(q.total),
            "other_orders_total": str(q.other_orders_total),
            "minimum": str(q.minimum),
            "shortfall": str(q.shortfall),
            "problems": q.problems,
            "ok": q.ok,
        }
