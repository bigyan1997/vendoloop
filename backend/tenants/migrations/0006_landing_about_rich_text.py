"""The landing page's "About you" becomes formatted text (common/richtext.py). Existing text is
kept: one paragraph per line."""

from django.db import migrations, models

import common.richtext
import tenants.validators


def forwards(apps, schema_editor):
    Tenant = apps.get_model("tenants", "Tenant")
    for tenant in Tenant.objects.exclude(landing_about=""):
        tenant.landing_about_doc = common.richtext.doc_from_text(tenant.landing_about)
        tenant.save(update_fields=["landing_about_doc"])


class Migration(migrations.Migration):
    dependencies = [("tenants", "0005_logo_and_cover_uploads")]

    operations = [
        migrations.AddField(
            model_name="tenant",
            name="landing_about_doc",
            field=models.JSONField(default=common.richtext.empty_doc),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
        migrations.RemoveField(model_name="tenant", name="landing_about"),
        migrations.RenameField("tenant", "landing_about_doc", "landing_about"),
        migrations.AlterField(
            model_name="tenant",
            name="landing_about",
            field=models.JSONField(
                default=common.richtext.empty_doc,
                validators=[tenants.validators.validate_landing_about],
            ),
        ),
    ]
