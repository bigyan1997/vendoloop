from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .models import Category, PrivacyGroup, Product, Supplier, Variant
from .options import clean_definition as clean_options
from .selectors import cutoff_rule
from .services import description_fields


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
    parent = TenantRelatedField(Category, allow_null=True, required=False)
    path = serializers.CharField(read_only=True)  # "Breads / Loaves"

    class Meta:
        model = Category
        fields = [
            "id", "name", "parent", "path", "sort_order", "is_active", "cutoff_days_before",
            "cutoff_time",
        ]  # fmt: skip

    def validate_name(self, value):
        return " ".join(value.split())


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
    privacy_groups = TenantRelatedField(PrivacyGroup, many=True, required=False)
    extra_categories = TenantRelatedField(Category, many=True, required=False)
    variants = VariantSerializer(many=True, read_only=True)
    photo_url = serializers.CharField(read_only=True)
    # Declared so the strict check runs here, with the plain copy made from it in validate().
    description_rich = serializers.JSONField(required=False)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "description",
            "description_rich",
            "category",
            "extra_categories",
            "supplier",
            "image_url",
            "photo_url",
            "is_active",
            "archived_at",
            "privacy_groups",
            "options",
            "variants",
        ]
        read_only_fields = ["archived_at"]

    def validate_name(self, value):
        return value.strip()

    def validate_options(self, value):
        try:
            return clean_options(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error

    def validate(self, attrs):
        """The formatted description wins; plain text (older clients) is turned into one."""
        attrs = super().validate(attrs)
        if "description_rich" in attrs or "description" in attrs:
            try:
                attrs.update(
                    description_fields(
                        rich=attrs.get("description_rich"), text=attrs.get("description")
                    )
                )
            except DjangoValidationError as error:
                raise serializers.ValidationError({"description_rich": error.messages}) from error
        return attrs


class NewProductSerializer(ProductSerializer):
    """Creating a product: it needs at least one variant, or there's nothing to order."""

    variants = VariantSerializer(many=True, required=True)

    class Meta(ProductSerializer.Meta):
        pass

    def validate_variants(self, value):
        if not value:
            raise serializers.ValidationError("Add at least one variant (size or pack).")
        return value


class PrivacyGroupSerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)
    customer_ids = serializers.SerializerMethodField()

    class Meta:
        model = PrivacyGroup
        fields = ["id", "name", "product_count", "customer_ids"]

    def validate_name(self, value):
        return value.strip()

    def get_customer_ids(self, group) -> list:
        return sorted(c.pk for c in group.customers.all())


class CustomerPrivacySerializer(serializers.Serializer):
    privacy_groups = TenantRelatedField(PrivacyGroup, many=True)


# --- Café portal ----------------------------------------------------------------------------
# Cafés see what they can order, nothing internal: no supplier, no archived items, and only
# their own price (never the base price or how it was worked out).


class BrowseVariantSerializer(serializers.ModelSerializer):
    price = serializers.SerializerMethodField()
    breaks = serializers.SerializerMethodField()

    class Meta:
        model = Variant
        fields = [
            "id", "sku", "name", "unit", "pack_size", "gst_applicable", "price", "breaks",
            "notice_days", "closes_at",
        ]  # fmt: skip

    notice_days = serializers.SerializerMethodField()
    closes_at = serializers.SerializerMethodField()

    def get_notice_days(self, variant) -> int:
        """Days before delivery this product closes (0 = on the day)."""
        return cutoff_rule(variant).days_before

    def get_closes_at(self, variant) -> str:
        """The time it closes on that day, Sydney time, "HH:MM"."""
        return cutoff_rule(variant).at.strftime("%H:%M")

    def _price(self, variant):
        return self.context["prices"][variant.pk]

    def get_price(self, variant) -> str:
        """This café's price for one, ex GST."""
        return str(self._price(variant).unit_price)

    def get_breaks(self, variant) -> list:
        """Cheaper prices from a quantity up, e.g. [{"min_qty": 10, "price": "4.10"}]."""
        price = self._price(variant)
        return [
            {"min_qty": b.min_qty, "price": str(b.price)}
            for b in price.breaks
            if b.min_qty > 1 and b.price < price.unit_price
        ]


class BrowseProductSerializer(serializers.ModelSerializer):
    variants = BrowseVariantSerializer(source="orderable", many=True)
    image_url = serializers.CharField(source="photo_url", read_only=True)

    class Meta:
        model = Product
        fields = [
            "id", "name", "description", "description_rich", "image_url", "options", "variants",
        ]  # fmt: skip


class PreviewProductSerializer(BrowseProductSerializer):
    only_some_customers = serializers.SerializerMethodField()

    class Meta(BrowseProductSerializer.Meta):
        fields = [*BrowseProductSerializer.Meta.fields, "only_some_customers"]

    def get_only_some_customers(self, product) -> bool:
        return bool(product.privacy_groups.all())


class PreviewCategorySerializer(serializers.ModelSerializer):
    products = PreviewProductSerializer(source="orderable", many=True)

    class Meta:
        model = Category
        fields = ["id", "name", "parent", "products"]


class BrowseCategorySerializer(serializers.ModelSerializer):
    products = BrowseProductSerializer(source="orderable", many=True)

    class Meta:
        model = Category
        fields = ["id", "name", "parent", "products"]
