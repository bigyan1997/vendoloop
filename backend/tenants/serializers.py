from rest_framework import serializers

from .models import Tenant


class OrderingSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tenant
        fields = ["default_cutoff_days_before", "default_cutoff_time"]
