"""Django admin (platform staff only, read-only). Wholesalers manage prices in the app,
where every change is audit-logged."""

from django.contrib import admin

from .models import CustomerGroup, CustomerPriceOverride, CustomerPricing, PriceList, PriceListItem


class ReadOnlyAdmin(admin.ModelAdmin):
    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(PriceList)
class PriceListAdmin(ReadOnlyAdmin):
    list_display = ["name", "tenant", "archived_at"]
    list_filter = ["tenant"]
    search_fields = ["name"]


@admin.register(PriceListItem)
class PriceListItemAdmin(ReadOnlyAdmin):
    list_display = ["price_list", "variant", "min_qty", "price", "tenant"]
    list_filter = ["tenant"]
    search_fields = ["variant__sku", "price_list__name"]


@admin.register(CustomerGroup)
class CustomerGroupAdmin(ReadOnlyAdmin):
    list_display = ["name", "discount_percent", "tenant"]
    list_filter = ["tenant"]


@admin.register(CustomerPricing)
class CustomerPricingAdmin(ReadOnlyAdmin):
    list_display = ["customer", "price_list", "group", "tenant"]
    list_filter = ["tenant"]
    search_fields = ["customer__business_name"]


@admin.register(CustomerPriceOverride)
class CustomerPriceOverrideAdmin(ReadOnlyAdmin):
    list_display = ["customer", "variant", "price", "tenant"]
    list_filter = ["tenant"]
    search_fields = ["customer__business_name", "variant__sku"]
