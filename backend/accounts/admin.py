from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import AuditEvent, Customer, Membership, User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    ordering = ["email"]
    list_display = ["email", "full_name", "email_verified_at", "is_active", "is_staff"]
    search_fields = ["email", "full_name"]
    list_filter = ["is_active", "is_staff"]
    readonly_fields = ["date_joined", "last_login", "token_version"]
    fieldsets = [
        (None, {"fields": ["email", "password"]}),
        ("Details", {"fields": ["full_name", "phone", "email_verified_at"]}),
        ("Access", {"fields": ["is_active", "is_staff", "is_superuser", "token_version"]}),
        ("Dates", {"fields": ["date_joined", "last_login"]}),
    ]
    add_fieldsets = [
        (None, {"classes": ["wide"], "fields": ["email", "full_name", "password1", "password2"]}),
    ]


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ["business_name", "tenant", "status", "suburb", "state", "created_at"]
    list_filter = ["status", "tenant", "state"]
    search_fields = ["business_name", "abn"]


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ["user", "tenant", "role", "customer", "is_active"]
    list_filter = ["role", "tenant", "is_active"]
    search_fields = ["user__email"]


@admin.register(AuditEvent)
class AuditEventAdmin(admin.ModelAdmin):
    list_display = ["created_at", "action", "tenant", "actor", "target_type", "target_id"]
    list_filter = ["action", "tenant"]

    # Audit entries are read-only, even for platform staff.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


from .admin_auth import install as _install_admin_two_factor  # noqa: E402

_install_admin_two_factor()
