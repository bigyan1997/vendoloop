from django.contrib import admin

from .models import WaitlistEntry


@admin.register(WaitlistEntry)
class WaitlistEntryAdmin(admin.ModelAdmin):
    list_display = [
        "business_name",
        "contact_name",
        "email",
        "sells",
        "customers",
        "plan",
        "wants_demo",
        "status",
        "created_at",
    ]
    list_filter = ["status", "plan", "sells", "customers", "wants_demo"]
    search_fields = ["business_name", "contact_name", "email"]
    readonly_fields = ["times_submitted", "created_at", "updated_at"]
    fieldsets = [
        (
            "What they told us",
            {
                "fields": [
                    "business_name",
                    "contact_name",
                    "email",
                    "phone",
                    "sells",
                    "customers",
                    "plan",
                    "wants_demo",
                    "message",
                ]
            },
        ),
        ("Follow-up", {"fields": ["status", "staff_notes"]}),
        ("Dates", {"fields": ["times_submitted", "created_at", "updated_at"]}),
    ]
