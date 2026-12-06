from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsTenantAdmin, IsTenantOwner

from . import services
from .selectors import tenant_config
from .serializers import OrderingSettingsSerializer


@api_view(["GET"])
@permission_classes([AllowAny])
def tenant_config_view(request):
    """Public: the frontend calls this on load to brand the page for this wholesaler."""
    if request.tenant is None:
        raise NotFound("No wholesaler at this address.")
    return Response(tenant_config(request.tenant))


class _ReadAdminWriteOwner(IsTenantOwner):
    """Staff can see the settings; only the owner can change them."""

    def has_permission(self, request, view):
        if request.method == "GET":
            return IsTenantAdmin().has_permission(request, view)
        return super().has_permission(request, view)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, _ReadAdminWriteOwner])
def ordering_settings_view(request):
    """The default cutoff: {"default_cutoff_days_before": 1, "default_cutoff_time": "14:00"}"""
    tenant = request.tenant
    if request.method == "PATCH":
        serializer = OrderingSettingsSerializer(tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        tenant = services.update_ordering_settings(request, tenant, serializer.validated_data)
    return Response(OrderingSettingsSerializer(tenant).data)
