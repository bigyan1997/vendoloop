"""Input checks and output shapes for the pricing API. Money goes out as strings ("4.50")."""

from decimal import Decimal

from rest_framework import serializers

from catalog.selectors import variants_for_admin

from .models import CustomerGroup, CustomerPriceOverride, PriceList, PriceListItem
from .selectors import any_price_list, groups_for_admin
from .services import VariantBreaks

MAX_MIN_QTY = 100_000
MONEY = {"max_digits": 12, "decimal_places": 2, "min_value": Decimal("0")}


class TenantPrimaryKey(serializers.PrimaryKeyRelatedField):
    """An id that must belong to the request's wholesaler. Another wholesaler's id reads as
    "doesn't exist", the same as a wrong number, so nothing leaks about other wholesalers."""

    def __init__(self, queryset_for_tenant, **kwargs):
        self.queryset_for_tenant = queryset_for_tenant
        super().__init__(queryset=PriceList.objects.none(), **kwargs)

    def get_queryset(self):
        return self.queryset_for_tenant(self.context["tenant"])


def _live_variants(tenant):
    return variants_for_admin(tenant).filter(archived_at__isnull=True)


def _live_price_lists(tenant):
    return any_price_list(tenant).filter(archived_at__isnull=True)


# --- Price lists ----------------------------------------------------------------------------


class PriceListSerializer(serializers.ModelSerializer):
    variant_count = serializers.IntegerField(read_only=True, default=0)
    customer_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = PriceList
        fields = ["id", "name", "archived_at", "variant_count", "customer_count"]
        read_only_fields = ["archived_at"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a name.")
        return value


class PriceListItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = PriceListItem
        fields = ["variant", "min_qty", "price"]


class BreakSerializer(serializers.Serializer):
    min_qty = serializers.IntegerField(min_value=1, max_value=MAX_MIN_QTY)
    price = serializers.DecimalField(**MONEY)


class VariantBreaksSerializer(serializers.Serializer):
    variant = TenantPrimaryKey(_live_variants)
    breaks = BreakSerializer(many=True, max_length=20)


class SetBreaksSerializer(serializers.Serializer):
    """{"variants": [{"variant": 12, "breaks": [{"min_qty": 1, "price": "4.50"}]}, ...]}
    Each variant named gets exactly these breaks; an empty list takes it off the list."""

    variants = VariantBreaksSerializer(many=True, max_length=5000, allow_empty=False)

    def validate_variants(self, value):
        ids = [row["variant"].pk for row in value]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("A variant appears twice.")
        for row in value:
            quantities = [b["min_qty"] for b in row["breaks"]]
            if len(set(quantities)) != len(quantities):
                raise serializers.ValidationError(
                    f"{row['variant'].sku}: each break needs its own minimum quantity."
                )
        return value

    def to_changes(self) -> list[VariantBreaks]:
        return [
            VariantBreaks(row["variant"], [(b["min_qty"], b["price"]) for b in row["breaks"]])
            for row in self.validated_data["variants"]
        ]


# --- Groups ---------------------------------------------------------------------------------


class GroupSerializer(serializers.ModelSerializer):
    customer_count = serializers.IntegerField(read_only=True, default=0)
    discount_percent = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal("0"), max_value=Decimal("100")
    )

    class Meta:
        model = CustomerGroup
        fields = ["id", "name", "discount_percent", "customer_count"]

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Enter a name.")
        return value


# --- Cafés ----------------------------------------------------------------------------------


class AssignPricingSerializer(serializers.Serializer):
    """Either key can be left out (keep it) or null (take the café off it)."""

    price_list = TenantPrimaryKey(_live_price_lists, allow_null=True, required=False)
    group = TenantPrimaryKey(groups_for_admin, allow_null=True, required=False)


class OverrideSerializer(serializers.ModelSerializer):
    variant = TenantPrimaryKey(_live_variants)
    price = serializers.DecimalField(**MONEY)
    sku = serializers.CharField(source="variant.sku", read_only=True)
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True)
    base_price = serializers.DecimalField(
        source="variant.base_price", max_digits=12, decimal_places=2, read_only=True
    )

    class Meta:
        model = CustomerPriceOverride
        fields = ["id", "variant", "sku", "product_name", "variant_name", "base_price", "price"]


class OverridePriceSerializer(serializers.Serializer):
    price = serializers.DecimalField(**MONEY)


class QuoteQuerySerializer(serializers.Serializer):
    variant = TenantPrimaryKey(_live_variants)
    qty = serializers.IntegerField(min_value=1, max_value=MAX_MIN_QTY, default=1)


def price_data(price) -> dict:
    """A selectors.Price as JSON."""
    return {
        "unit_price": str(price.unit_price),
        "source": price.source,
        "label": price.label,
        "base_price": str(price.base_price),
        "breaks": [{"min_qty": b.min_qty, "price": str(b.price)} for b in price.breaks],
    }
