import re

from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.text import slugify

from tenants.selectors import tenant_url

from . import services
from .models import WaitlistEntry


class SetUpAccountForm(forms.Form):
    name = forms.CharField(label="Business name", max_length=120)
    slug = forms.CharField(
        label="Web address",
        max_length=63,
        help_text=f"Lowercase letters, numbers and hyphens. Their site will be "
        f"<address>.{settings.PLATFORM_DOMAIN}. This can't be changed later.",
    )


LEGAL_ENDINGS = re.compile(r"[\s,]+(pty\.?\s*ltd\.?|pty\.?|ltd\.?|limited)\s*$", re.IGNORECASE)


def suggested_name(business_name: str) -> str:
    """'Harbour Bakehouse Pty Ltd' -> 'Harbour Bakehouse': the name cafés see on the site."""
    return LEGAL_ENDINGS.sub("", business_name).strip()[:120]


def suggested_slug(business_name: str) -> str:
    """'Harbour Bakehouse Pty Ltd' -> 'harbour-bakehouse'. Only a suggestion: the form
    checks it properly (format, reserved words, already taken)."""
    return slugify(suggested_name(business_name))[:63].strip("-")


@admin.register(WaitlistEntry)
class WaitlistEntryAdmin(admin.ModelAdmin):
    change_form_template = "admin/marketing/waitlistentry/change_form.html"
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
    readonly_fields = ["tenant", "times_submitted", "created_at", "updated_at"]
    actions = ["set_up_account_action"]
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
        ("Follow-up", {"fields": ["status", "staff_notes", "tenant"]}),
        ("Dates", {"fields": ["times_submitted", "created_at", "updated_at"]}),
    ]

    def get_urls(self):
        return [
            path(
                "<int:pk>/set-up-account/",
                self.admin_site.admin_view(self.set_up_account_view),
                name="marketing_waitlistentry_set_up",
            ),
            *super().get_urls(),
        ]

    @admin.action(description="Set up account for the selected entry")
    def set_up_account_action(self, request, queryset):
        if queryset.count() != 1:
            self.message_user(request, "Tick exactly one entry to set up.", messages.WARNING)
            return None
        return redirect("admin:marketing_waitlistentry_set_up", pk=queryset.get().pk)

    def set_up_account_view(self, request, pk):
        # Creating a wholesaler is a platform-level power: superusers, or staff given it.
        if not request.user.has_perm("tenants.add_tenant"):
            raise PermissionDenied
        entry = get_object_or_404(WaitlistEntry, pk=pk)
        change_url = reverse("admin:marketing_waitlistentry_change", args=[entry.pk])
        if entry.tenant_id is not None:
            self.message_user(request, "This entry already has an account.", messages.WARNING)
            return redirect(change_url)

        if request.method == "POST":
            form = SetUpAccountForm(request.POST)
            if form.is_valid():
                try:
                    tenant = services.set_up_account(request, entry, **form.cleaned_data)
                except ValidationError as error:
                    for field, errors in error.message_dict.items():
                        form.add_error(field if field in form.fields else None, errors)
                except services.AccountAlreadySetUp as error:
                    self.message_user(request, error.message, messages.WARNING)
                    return redirect(change_url)
                else:
                    self.message_user(
                        request,
                        f"{tenant.name} is set up at {tenant_url(tenant, '/')}. "
                        f"An invitation to set their password was emailed to {entry.email}.",
                        messages.SUCCESS,
                    )
                    return redirect(change_url)
        else:
            form = SetUpAccountForm(
                initial={
                    "name": suggested_name(entry.business_name),
                    "slug": suggested_slug(entry.business_name),
                }
            )

        context = {
            **self.admin_site.each_context(request),
            "title": f"Set up an account for {entry.business_name}",
            "opts": self.model._meta,
            "entry": entry,
            "form": form,
            "change_url": change_url,
        }
        return TemplateResponse(
            request, "admin/marketing/waitlistentry/set_up_account.html", context
        )
