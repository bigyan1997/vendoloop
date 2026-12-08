from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsTenantAdmin, IsTenantOwner
from accounts.throttling import ApplyUserThrottle

from . import services
from .selectors import admin_overview, holidays_for_admin, logo_url, tenant_config
from .serializers import (
    BrandingSerializer,
    HolidaySerializer,
    LandingSerializer,
    OrderingSettingsSerializer,
)


@api_view(["GET"])
@permission_classes([AllowAny])
def tenant_config_view(request):
    """Public: the frontend calls this on load to brand the page for this wholesaler."""
    if request.tenant is None:
        # Vendoloop's own site. The code tells the frontend to show the marketing site; an
        # unknown wholesaler address gets a plain 404 from TenantMiddleware instead.
        raise NotFound("No wholesaler at this address.", code="platform_site")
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
    """Default cutoff, delivery weekdays (0 = Monday), minimum order (ex GST, per delivery
    date), payment terms in days and the email new orders go to."""
    tenant = request.tenant
    if request.method == "PATCH":
        serializer = OrderingSettingsSerializer(tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        tenant = services.update_ordering_settings(request, tenant, serializer.validated_data)
    return Response(OrderingSettingsSerializer(tenant).data)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, _ReadAdminWriteOwner])
def branding_view(request):
    """{"brand_color": "#2F6B3A"} or "" for Vendoloop orange. Shown in the café portal."""
    tenant = request.tenant
    if request.method == "PATCH":
        serializer = BrandingSerializer(tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        tenant = services.update_branding(request, tenant, serializer.validated_data)
    return Response(BrandingSerializer(tenant).data)


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, _ReadAdminWriteOwner])
def landing_view(request):
    """The public landing page's words (see LandingSerializer). Staff read, owner edits."""
    tenant = request.tenant
    if request.method == "PATCH":
        serializer = LandingSerializer(tenant, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        tenant = services.update_landing(request, tenant, serializer.validated_data)
    return Response(LandingSerializer(tenant).data)


class ImageUploadThrottle(ApplyUserThrottle):
    scope = "image_upload_user"


def _image(request, field):
    tenant = request.tenant
    if request.method == "DELETE":
        services.remove_image(request, tenant, field)
        return
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError({"file": "Choose an image to upload."})
    try:
        services.set_image(request, tenant, field, upload)
    except DjangoValidationError as error:
        raise ValidationError({"file": error.messages}) from error


@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated, IsTenantOwner])
@throttle_classes([ImageUploadThrottle])
def logo_view(request):
    """POST a file (form field "file") to replace the logo; DELETE to go back to initials."""
    _image(request, "logo")
    return Response({"logo_url": logo_url(request.tenant)}, status=status.HTTP_200_OK)


@api_view(["POST", "DELETE"])
@permission_classes([IsAuthenticated, IsTenantOwner])
@throttle_classes([ImageUploadThrottle])
def cover_view(request):
    """The landing page's cover photo. POST a file to replace it; DELETE to remove it."""
    _image(request, "landing_cover")
    cover = request.tenant.landing_cover
    return Response({"cover_url": cover.url if cover else None})


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def overview_view(request):
    """For the admin dashboard: what needs attention and how much of the plan is used."""
    return Response(admin_overview(request.tenant))


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, _ReadAdminWriteOwner])
def holidays_view(request):
    """Days with no deliveries, from today on: [{id, date, name}]. POST {date, name}."""
    from common.time import sydney_today

    tenant = request.tenant
    if request.method == "POST":
        serializer = HolidaySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        holiday = services.add_holiday(
            request, tenant, day=serializer.validated_data["date"],
            name=serializer.validated_data["name"],
        )  # fmt: skip
        return Response(HolidaySerializer(holiday).data, status=status.HTTP_201_CREATED)
    upcoming = holidays_for_admin(tenant).filter(date__gte=sydney_today())
    return Response(HolidaySerializer(upcoming, many=True).data)


@api_view(["DELETE"])
@permission_classes([IsAuthenticated, _ReadAdminWriteOwner])
def holiday_view(request, pk):
    holiday = holidays_for_admin(request.tenant).filter(pk=pk).first()
    if holiday is None:
        raise NotFound()
    services.remove_holiday(request, holiday)
    return Response(status=status.HTTP_204_NO_CONTENT)
