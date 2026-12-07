"""Pages move from a list of blocks to one rich-text document (pages/content.py).

Existing pages are converted: heading -> heading, paragraph -> paragraphs (a blank line
starts a new one, a single line break stays a line break), list -> bullet list,
image -> photo, button -> button.
"""

from django.db import migrations, models

import pages.content


def _text(text):
    return [{"type": "text", "text": text}] if text else []


def _paragraph(text):
    content = []
    for i, line in enumerate(text.split("\n")):
        if i:
            content.append({"type": "hardBreak"})
        content += _text(line)
    node = {"type": "paragraph"}
    if content:
        node["content"] = content
    return node


def blocks_to_doc(blocks):
    content = []
    for block in blocks or []:
        kind = block.get("type")
        if kind == "heading":
            content.append(
                {"type": "heading", "attrs": {"level": 2}, "content": _text(block["text"])}
            )
        elif kind == "paragraph":
            for part in block["text"].split("\n\n"):
                if part.strip():
                    content.append(_paragraph(part.strip()))
        elif kind == "list":
            items = [
                {"type": "listItem", "content": [{"type": "paragraph", "content": _text(item)}]}
                for item in block["items"]
            ]
            if items:
                content.append({"type": "bulletList", "content": items})
        elif kind == "image":
            attrs = {"image": block["image"], "alt": block["alt"], "caption": block["caption"]}
            content.append({"type": "photo", "attrs": attrs})
        elif kind == "button":
            content.append(
                {"type": "button", "attrs": {"label": block["label"], "link": block["link"]}}
            )
    return {"type": "doc", "content": content}


def forwards(apps, schema_editor):
    Page = apps.get_model("pages", "Page")
    for page in Page.objects.all():
        page.content = blocks_to_doc(page.content)
        page.save(update_fields=["content"])


class Migration(migrations.Migration):
    dependencies = [("pages", "0002_plan_page_limits")]

    operations = [
        migrations.RenameField("page", "blocks", "content"),
        migrations.RunPython(forwards, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="page",
            name="content",
            field=models.JSONField(
                default=pages.content.empty_doc, validators=[pages.content.validate_content]
            ),
        ),
    ]
