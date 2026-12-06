"""Django admin (platform staff only). Wholesalers manage their catalog in the app."""

from django.contrib import admin

from .models import Category, Product, Supplier, Variant


class NoDeleteAdmin(admin.ModelAdmin):
    """Catalog rows are archived, never deleted: orders point at them."""

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Supplier)
class SupplierAdmin(NoDeleteAdmin):
    list_display = ["name", "tenant", "email", "is_active"]
    list_filter = ["tenant", "is_active"]
    search_fields = ["name"]


@admin.register(Category)
class CategoryAdmin(NoDeleteAdmin):
    list_display = ["name", "tenant", "sort_order", "is_active"]
    list_filter = ["tenant", "is_active"]
    search_fields = ["name"]


class VariantInline(admin.TabularInline):
    model = Variant
    extra = 0
    fields = ["sku", "name", "unit", "pack_size", "base_price", "gst_applicable", "is_active"]
    readonly_fields = fields  # view only here; changes go through the app (audit-logged)
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Product)
class ProductAdmin(NoDeleteAdmin):
    list_display = ["name", "tenant", "category", "is_active", "archived_at"]
    list_filter = ["tenant", "is_active"]
    search_fields = ["name", "variants__sku"]
    inlines = [VariantInline]
