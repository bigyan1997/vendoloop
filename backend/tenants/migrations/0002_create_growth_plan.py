"""Creates the one plan we start with: Growth (the 14-day trial plan).

Limits and features follow the pricing table. Starter and Pro come with Stripe billing (phase 3).
"""

from django.db import migrations

GROWTH = {
    "code": "growth",
    "name": "Growth",
    "limits": {
        "customers": 150,
        "products": 2000,
        "price_lists": 10,
        "admin_users": 5,
        "sales_reps": 2,
    },
    "features": {
        "standing_orders": True,
        "branded_portal": True,
        "landing_page": True,
        "custom_domain": True,
        "xero": True,
        "production_lists": True,
        "inbox_excel_csv": True,
        "inbox_pdf_word_ai": False,
        "optimoroute_csv": True,
        "optimoroute_api": True,
        "optimoroute_two_way": False,
        "driver_app": False,
        "webhooks_api": False,
        "priority_support": False,
    },
}


def create_growth_plan(apps, schema_editor):
    Plan = apps.get_model("tenants", "Plan")
    Plan.objects.update_or_create(code=GROWTH["code"], defaults=GROWTH)


def remove_growth_plan(apps, schema_editor):
    Plan = apps.get_model("tenants", "Plan")
    Plan.objects.filter(code=GROWTH["code"], tenants__isnull=True).delete()


class Migration(migrations.Migration):
    dependencies = [("tenants", "0001_plan_and_tenant")]

    operations = [migrations.RunPython(create_growth_plan, remove_growth_plan)]
