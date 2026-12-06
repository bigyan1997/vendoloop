from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .selectors import tenant_config


@api_view(["GET"])
@permission_classes([AllowAny])
def tenant_config_view(request):
    """Public: the frontend calls this on load to brand the page for this wholesaler."""
    if request.tenant is None:
        raise NotFound("No wholesaler at this address.")
    return Response(tenant_config(request.tenant))
