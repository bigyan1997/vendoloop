"""Page endpoints. Owners edit; staff can look; visitors read published pages only."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsTenantAdmin, IsTenantOwner
from accounts.throttling import ApplyUserThrottle

from . import selectors, services
from .serializers import OrderSerializer, PageSerializer, PublicPageSerializer


class ReadAdminWriteOwner(IsTenantOwner):
    """Staff can see pages; only the owner can change them."""

    def has_permission(self, request, view):
        if request.method == "GET":
            return IsTenantAdmin().has_permission(request, view)
        return super().has_permission(request, view)


class ImageUploadThrottle(ApplyUserThrottle):
    scope = "image_upload_user"


EDIT = [IsAuthenticated, ReadAdminWriteOwner]


def _page(request, pk):
    return get_object_or_404(selectors.pages_for_admin(request.tenant), pk=pk)


def _out(page, code=status.HTTP_200_OK):
    page = selectors.pages_for_admin(page.tenant).get(pk=page.pk)  # fresh, with its photos
    return Response(PageSerializer(page).data, status=code)


@api_view(["GET", "POST"])
@permission_classes(EDIT)
def page_list_view(request):
    if request.method == "POST":
        serializer = PageSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        page = services.create_page(request, request.tenant, serializer.validated_data)
        return _out(page, status.HTTP_201_CREATED)
    pages = selectors.pages_for_admin(request.tenant)
    return Response(PageSerializer(pages, many=True).data)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes(EDIT)
def page_detail_view(request, pk):
    page = _page(request, pk)
    if request.method == "DELETE":
        services.delete_page(request, page)
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "PATCH":
        serializer = PageSerializer(page, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        page = services.update_page(request, page, serializer.validated_data)
    return _out(page)


@api_view(["POST"])
@permission_classes(EDIT)
@throttle_classes([ImageUploadThrottle])
def page_image_view(request, pk):
    """Upload a photo for this page (form field "file"). Returns {id, url} for an image block."""
    page = _page(request, pk)
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError({"file": "Choose an image to upload."})
    try:
        image = services.add_image(request, page, upload)
    except DjangoValidationError as error:
        raise ValidationError({"file": error.messages}) from error
    return Response({"id": image.pk, "url": image.image.url}, status=status.HTTP_201_CREATED)


@api_view(["PUT"])
@permission_classes(EDIT)
def page_order_view(request):
    """{"ids": [3, 1, 2]}: the new menu order. Every page, exactly once."""
    serializer = OrderSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.reorder_pages(request, request.tenant, serializer.validated_data["ids"])
    return Response(PageSerializer(selectors.pages_for_admin(request.tenant), many=True).data)


@api_view(["GET"])
@permission_classes([AllowAny])
def public_page_view(request, slug):
    """A published page for anyone. Drafts and other wholesalers' pages are simply 404."""
    page = selectors.published_page(request.tenant, slug) if request.tenant else None
    if page is None:
        raise NotFound("Page not found.")
    return Response(PublicPageSerializer(page).data)
