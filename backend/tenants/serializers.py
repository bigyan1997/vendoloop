from rest_framework import serializers

from .models import Tenant


class OrderingSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ["default_cutoff_days_before", "default_cutoff_time"]


class BrandingSerializer(serializers.ModelSerializer):
    """The portal's brand colour. Blank = Vendoloop orange.
    TODO(phase2): logo upload, once Cloudinary uploads are set up."""

    class Meta:
        model = Tenant
        fields = ["brand_color"]
