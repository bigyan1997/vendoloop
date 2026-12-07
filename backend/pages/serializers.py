from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from .content import clean_content
from .models import Page
from .selectors import image_urls


class PageSerializer(serializers.ModelSerializer):
    """For the admin: the page's document (photos carry `url` so the editor can show them;
    the server ignores `url` when saving) plus its uploaded photos."""

    # Declared so the strict rebuild below runs (the model checks again when saving).
    content = serializers.JSONField(required=False)
    images = serializers.SerializerMethodField()

    class Meta:
        model = Page
        fields = [
            "id", "title", "slug", "status", "in_header", "in_footer", "position",
            "content", "images", "updated_at",
        ]  # fmt: skip
        read_only_fields = ["position", "updated_at"]
        # Uniqueness is checked in the service with a friendly message.
        validators = []

    def get_images(self, page):
        return [{"id": pk, "url": url} for pk, url in image_urls(page).items()]

    def to_representation(self, page):
        data = super().to_representation(page)
        data["content"] = with_photo_urls(page.content, image_urls(page), keep_ids=True)
        return data

    def validate_title(self, value):
        return value.strip()

    def validate_content(self, value):
        try:
            return clean_content(value)
        except DjangoValidationError as error:
            raise serializers.ValidationError(error.messages) from error


class PublicPageSerializer(serializers.ModelSerializer):
    """For visitors: published content only. Photos carry their address instead of an id."""

    content = serializers.SerializerMethodField()

    class Meta:
        model = Page
        fields = ["title", "slug", "content"]

    def get_content(self, page):
        return with_photo_urls(page.content, image_urls(page), keep_ids=False)


def with_photo_urls(node: dict, urls: dict[int, str], keep_ids: bool) -> dict:
    """A copy of the document with each photo's `url` added. A photo whose file has gone is
    left out, so nobody ever sees a broken image."""
    if node["type"] == "photo":
        attrs = {**node["attrs"], "url": urls.get(node["attrs"]["image"])}
        if not keep_ids:
            attrs.pop("image")
        return {**node, "attrs": attrs}
    if "content" not in node:
        return node
    children = [
        with_photo_urls(child, urls, keep_ids)
        for child in node["content"]
        if child["type"] != "photo" or child["attrs"]["image"] in urls
    ]
    return {**node, "content": children}


class OrderSerializer(serializers.Serializer):
    ids = serializers.ListField(child=serializers.IntegerField(), max_length=500)
