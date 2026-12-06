from rest_framework import serializers

from .models import Category, Product, Supplier, Variant
from .selectors import cutoff_rule


class TenantRelatedField(serializers.PrimaryKeyRelatedField):
    """A foreign key that only accepts this wholesaler's rows. Another wholesaler's id
    gets the same "doesn't exist" error as an id that was never used."""

    def __init__(self, model, **kwargs):
        self.model = model
        super().__init__(**kwargs)

    def get_queryset(self):
        return self.model.objects.for_tenant(self.context["tenant"])


class CutoffPairMixin:
    """Both cutoff fields together, or neither. A clear message instead of a database error."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        instance = getattr(self, "instance", None)
        days = attrs.get("cutoff_days_before", getattr(instance, "cutoff_days_before", None))
        at = attrs.get("cutoff_time", getattr(instance, "cutoff_time", None))
        if (days is None) != (at is None):
            raise serializers.ValidationError(
                {"cutoff_time": "Set both the days before and the time, or leave both empty."}
            )
        return attrs


class SupplierSerializer(serializers.ModelSerializer):
    class Meta:
        model = Supplier
        fields = ["id", "name", "email", "phone", "is_active"]


class CategorySerializer(CutoffPairMixin, serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "sort_order", "is_active", "cutoff_days_before", "cutoff_time"]


class VariantSerializer(CutoffPairMixin, serializers.ModelSerializer):
    gst_applicable = serializers.BooleanField(required=True, allow_null=False)
    cutoff = serializers.SerializerMethodField()

    class Meta:
        model = Variant
        fields = [
            "id",
            "sku",
            "name",
            "unit",
            "pack_size",
            "base_price",
            "gst_applicable",
            "sort_order",
            "is_active",
            "archived_at",
            "cutoff_days_before",
            "cutoff_time",
            "cutoff",
        ]
        read_only_fields = ["archived_at"]

    def validate_sku(self, value):
        return value.strip()

    def get_cutoff(self, variant) -> dict:
        """The cutoff that actually applies, and where it comes from (variant/category/tenant)."""
        rule = cutoff_rule(variant)
        return {
            "days_before": rule.days_before,
            "time": rule.at.strftime("%H:%M"),
            "source": rule.source,
        }


class ProductSerializer(serializers.ModelSerializer):
    category = TenantRelatedField(Category)
    supplier = TenantRelatedField(Supplier, allow_null=True, required=False)
    variants = VariantSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "description",
            "category",
            "supplier",
            "image_url",
            "is_active",
            "archived_at",
            "variants",
        ]
        read_only_fields = ["archived_at"]

    def validate_name(self, value):
        return value.strip()


class NewProductSerializer(ProductSerializer):
    """Creating a product: it needs at least one variant, or there's nothing to order."""

    variants = VariantSerializer(many=True, required=True)

    class Meta(ProductSerializer.Meta):
        pass

    def validate_variants(self, value):
        if not value:
            raise serializers.ValidationError("Add at least one variant (size or pack).")
        return value


# --- Café portal ----------------------------------------------------------------------------
# Cafés see what they can order, nothing internal: no supplier, no archived items, no price yet.


class BrowseVariantSerializer(serializers.ModelSerializer):
    class Meta:
        model = Variant
        fields = ["id", "sku", "name", "unit", "pack_size", "gst_applicable"]
        # TODO(phase1): add the café's own price once pricing.get_price() exists.


class BrowseProductSerializer(serializers.ModelSerializer):
    variants = BrowseVariantSerializer(source="orderable", many=True)

    class Meta:
        model = Product
        fields = ["id", "name", "description", "image_url", "variants"]


class BrowseCategorySerializer(serializers.ModelSerializer):
    products = BrowseProductSerializer(source="orderable", many=True)

    class Meta:
        model = Category
        fields = ["id", "name", "products"]
