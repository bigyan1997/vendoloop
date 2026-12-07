"""Products get a formatted description (bold, lists, links), made from the existing
plain-text description. `description` stays as its plain-text copy."""

from django.db import migrations, models

import catalog.validators
import common.richtext


def forwards(apps, schema_editor):
    Product = apps.get_model("catalog", "Product")
    for product in Product.objects.exclude(description=""):
        doc = common.richtext.doc_from_text(product.description)
        product.description_rich = doc
        product.description = common.richtext.plain_text(doc)
        product.save(update_fields=["description_rich", "description"])


class Migration(migrations.Migration):
    dependencies = [("catalog", "0003_product_image")]

    operations = [
        migrations.AddField(
            model_name="product",
            name="description_rich",
            field=models.JSONField(
                default=common.richtext.empty_doc,
                validators=[catalog.validators.validate_description],
            ),
        ),
        migrations.AlterField(
            model_name="product",
            name="description",
            field=models.TextField(blank=True, max_length=3000),
        ),
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
