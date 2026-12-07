"""Adds the "pages" limit to every plan: Starter 3, Growth 10, Pro unlimited (agreed 07/12/2026).

A plan with any other code gets 3 (the smallest), so nobody gets more than intended by accident.
A limit that's already set is left alone.
"""

from django.db import migrations

PAGE_LIMITS = {"starter": 3, "growth": 10, "pro": None}


def add_page_limits(apps, schema_editor):
    Plan = apps.get_model("tenants", "Plan")
    for plan in Plan.objects.all():
        if "pages" not in plan.limits:
            plan.limits = {**plan.limits, "pages": PAGE_LIMITS.get(plan.code, 3)}
            plan.save(update_fields=["limits"])


def remove_page_limits(apps, schema_editor):
    Plan = apps.get_model("tenants", "Plan")
    for plan in Plan.objects.all():
        if "pages" in plan.limits:
            plan.limits = {k: v for k, v in plan.limits.items() if k != "pages"}
            plan.save(update_fields=["limits"])


class Migration(migrations.Migration):
    dependencies = [
        ("pages", "0001_pages"),
        ("tenants", "0005_logo_and_cover_uploads"),
    ]

    operations = [migrations.RunPython(add_page_limits, remove_page_limits)]
