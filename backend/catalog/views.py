"""Catalog endpoints. Thin: check input, call a service, return the result.

Admin endpoints need a wholesaler owner or staff member with two-factor on (IsTenantAdmin).
The café endpoint (browse) needs an approved café. Everything is limited to the wholesaler
whose address the request came in on: another wholesaler's ids simply return 404.
"""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsApprovedCustomer, IsTenantAdmin
from accounts.selectors import customers_for_admin
from accounts.throttling import ApplyUserThrottle
from accounts.view_as import acting_customer
from common import csv_files
from pricing.selectors import base_prices, prices_for

from . import importer, selectors, services
from .serializers import (
    BrowseCategorySerializer,
    CategorySerializer,
    CustomerPrivacySerializer,
    NewProductSerializer,
    PreviewCategorySerializer,
    PrivacyGroupSerializer,
    ProductSerializer,
    SupplierSerializer,
    VariantSerializer,
)

ADMIN = [IsAuthenticated, IsTenantAdmin]


class CatalogImportThrottle(ApplyUserThrottle):
    scope = "catalog_import_user"


class ImageUploadThrottle(ApplyUserThrottle):
    scope = "image_upload_user"


def _context(request) -> dict:
    return {"request": request, "tenant": request.tenant}


def _validated(serializer_class, request, instance=None) -> dict:
    serializer = serializer_class(
        instance, data=request.data, partial=instance is not None, context=_context(request)
    )
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _out(serializer_class, request, obj, code=status.HTTP_200_OK) -> Response:
    return Response(serializer_class(obj, context=_context(request)).data, status=code)


# --- Suppliers ------------------------------------------------------------------------------


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def supplier_list_view(request):
    if request.method == "POST":
        supplier = services.create_supplier(
            request, request.tenant, _validated(SupplierSerializer, request)
        )
        return _out(SupplierSerializer, request, supplier, status.HTTP_201_CREATED)
    suppliers = selectors.suppliers_for_admin(request.tenant)
    return Response(SupplierSerializer(suppliers, many=True).data)


@api_view(["GET", "PATCH"])
@permission_classes(ADMIN)
def supplier_detail_view(request, pk):
    supplier = get_object_or_404(selectors.suppliers_for_admin(request.tenant), pk=pk)
    if request.method == "PATCH":
        data = _validated(SupplierSerializer, request, supplier)
        supplier = services.update_supplier(request, supplier, data)
    return _out(SupplierSerializer, request, supplier)


# --- Categories -----------------------------------------------------------------------------


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def category_list_view(request):
    if request.method == "POST":
        category = services.create_category(
            request, request.tenant, _validated(CategorySerializer, request)
        )
        return _out(CategorySerializer, request, category, status.HTTP_201_CREATED)
    categories = selectors.categories_for_admin(request.tenant)
    return Response(CategorySerializer(categories, many=True).data)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes(ADMIN)
def category_detail_view(request, pk):
    category = get_object_or_404(selectors.categories_for_admin(request.tenant), pk=pk)
    if request.method == "DELETE":
        services.delete_category(request, category)
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "PATCH":
        data = _validated(CategorySerializer, request, category)
        category = services.update_category(request, category, data)
    return _out(CategorySerializer, request, category)


@api_view(["POST"])
@permission_classes(ADMIN)
def category_delete_empty_view(request):
    """Tidy up: delete every category with no products and no subcategories."""
    return Response({"deleted": services.delete_empty_categories(request, request.tenant)})


# --- Products and variants ------------------------------------------------------------------


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def product_list_view(request):
    """GET ?archived=1 (archived ones) &category=<id> &q=<name or SKU>"""
    if request.method == "POST":
        data = dict(_validated(NewProductSerializer, request))
        variants = data.pop("variants")
        product = services.create_product(request, request.tenant, data, variants)
        return _out(ProductSerializer, request, product, status.HTTP_201_CREATED)
    category = request.query_params.get("category") or None
    if category is not None and not category.isdigit():
        raise ValidationError({"category": "Must be a category id."})
    products = selectors.products_for_admin(
        request.tenant,
        archived=request.query_params.get("archived") == "1",
        category_id=category,
        search=request.query_params.get("q", "").strip()[:100],
    )
    # TODO(phase1): pagination once catalogs get long.
    return Response(ProductSerializer(products, many=True, context=_context(request)).data)


def _product(request, pk):
    return get_object_or_404(selectors.any_product(request.tenant), pk=pk)


@api_view(["GET", "PATCH"])
@permission_classes(ADMIN)
def product_detail_view(request, pk):
    product = _product(request, pk)
    if request.method == "PATCH":
        product = services.update_product(
            request, product, _validated(ProductSerializer, request, product)
        )
    return _out(ProductSerializer, request, product)


@api_view(["POST"])
@permission_classes(ADMIN)
def product_archive_view(request, pk):
    return _out(
        ProductSerializer, request, services.archive_product(request, _product(request, pk))
    )


@api_view(["POST"])
@permission_classes(ADMIN)
def product_restore_view(request, pk):
    return _out(
        ProductSerializer, request, services.restore_product(request, _product(request, pk))
    )


@api_view(["POST", "DELETE"])
@permission_classes(ADMIN)
@throttle_classes([ImageUploadThrottle])
def product_image_view(request, pk):
    """POST a file (form field "file") to replace the product photo; DELETE to remove it."""
    product = _product(request, pk)
    if request.method == "DELETE":
        product = services.remove_product_image(request, product)
    else:
        upload = request.FILES.get("file")
        if upload is None:
            raise ValidationError({"file": "Choose an image to upload."})
        try:
            product = services.set_product_image(request, product, upload)
        except DjangoValidationError as error:
            raise ValidationError({"file": error.messages}) from error
    return _out(ProductSerializer, request, product)


@api_view(["POST"])
@permission_classes(ADMIN)
def product_add_variant_view(request, pk):
    product = _product(request, pk)
    variant = services.add_variant(request, product, _validated(VariantSerializer, request))
    return _out(VariantSerializer, request, variant, status.HTTP_201_CREATED)


def _variant(request, pk):
    return get_object_or_404(selectors.variants_for_admin(request.tenant), pk=pk)


@api_view(["GET", "PATCH"])
@permission_classes(ADMIN)
def variant_detail_view(request, pk):
    variant = _variant(request, pk)
    if request.method == "PATCH":
        variant = services.update_variant(
            request, variant, _validated(VariantSerializer, request, variant)
        )
    return _out(VariantSerializer, request, variant)


@api_view(["POST"])
@permission_classes(ADMIN)
def variant_archive_view(request, pk):
    return _out(
        VariantSerializer, request, services.archive_variant(request, _variant(request, pk))
    )


@api_view(["POST"])
@permission_classes(ADMIN)
def variant_restore_view(request, pk):
    return _out(
        VariantSerializer, request, services.restore_variant(request, _variant(request, pk))
    )


# --- Privacy groups ---------------------------------------------------------------------------


def _privacy_group_out(request, pk, code=status.HTTP_200_OK):
    group = selectors.privacy_groups_for_admin(request.tenant).get(pk=pk)
    return Response(PrivacyGroupSerializer(group).data, status=code)


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def privacy_group_list_view(request):
    if request.method == "POST":
        data = _validated(PrivacyGroupSerializer, request)
        group = services.create_privacy_group(request, request.tenant, name=data["name"])
        return _privacy_group_out(request, group.pk, status.HTTP_201_CREATED)
    groups = selectors.privacy_groups_for_admin(request.tenant)
    return Response(PrivacyGroupSerializer(groups, many=True).data)


@api_view(["PATCH", "DELETE"])
@permission_classes(ADMIN)
def privacy_group_detail_view(request, pk):
    group = get_object_or_404(selectors.privacy_groups_for_admin(request.tenant), pk=pk)
    if request.method == "DELETE":
        services.delete_privacy_group(request, group)
        return Response(status=status.HTTP_204_NO_CONTENT)
    data = _validated(PrivacyGroupSerializer, request, group)
    services.rename_privacy_group(request, group, name=data["name"])
    return _privacy_group_out(request, pk)


@api_view(["GET", "PUT"])
@permission_classes(ADMIN)
def customer_privacy_view(request, pk):
    """Which privacy groups one café is in: {"privacy_groups": [1, 4]}."""
    customer = get_object_or_404(customers_for_admin(request.tenant), pk=pk)
    if request.method == "PUT":
        data = _validated(CustomerPrivacySerializer, request)
        services.set_customer_privacy_groups(request, customer, data["privacy_groups"])
    return Response({"privacy_groups": selectors.privacy_group_ids_for(customer)})


# --- CSV import -----------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes(ADMIN)
def import_template_view(request):
    return csv_files.template_response(
        importer, "vendoloop-products-template", request.query_params.get("type", "")
    )


def _upload(request):
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError({"file": "Choose a CSV file to upload."})
    return upload


def _import_options(request) -> dict:
    """Where the file comes from (our template or a B2B Wave export) and, for B2B Wave,
    whether products switched off there come in too (hidden)."""
    source = request.data.get("source") or "vendoloop"
    if source not in importer.SOURCES:
        raise ValidationError({"source": "Unknown file type."})
    return {"source": source, "include_inactive": request.data.get("include_inactive") == "yes"}


def _import(request, run, *, errors_status):
    try:
        result = run(_upload(request), **_import_options(request))
    except importer.ImportFileError as error:
        return Response({"detail": str(error), "code": "import_file_error"}, status=400)
    if not result["can_import"]:
        return Response({**result, "code": "import_has_errors"}, status=errors_status)
    return Response(result)


@api_view(["POST"])
@permission_classes(ADMIN)
@throttle_classes([CatalogImportThrottle])
def import_preview_view(request):
    """Step 1: upload the file, get back what would change and any errors. Nothing is saved."""
    return _import(
        request,
        lambda upload, **opts: importer.preview(request.tenant, upload, **opts),
        errors_status=200,
    )


@api_view(["POST"])
@permission_classes(ADMIN)
@throttle_classes([CatalogImportThrottle])
def import_commit_view(request):
    """Step 2: upload the same file again to save it. All rows or nothing."""
    return _import(
        request,
        lambda upload, **opts: importer.commit(request, request.tenant, upload, **opts),
        errors_status=400,
    )


# --- Café portal ----------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsApprovedCustomer])
def browse_view(request):
    """Everything an approved café can order, grouped by category, at this café's prices."""
    customer = acting_customer(request)
    categories = list(selectors.browse(request.tenant, customer))
    variants = [v for c in categories for p in c.orderable for v in p.orderable]
    context = {"prices": prices_for(customer, variants)}
    return Response(BrowseCategorySerializer(categories, many=True, context=context).data)


@api_view(["GET"])
@permission_classes(ADMIN)
def browse_preview_view(request):
    """The catalogue as customers see it, for the wholesaler's team: read-only, base prices."""
    categories = list(selectors.browse_preview(request.tenant))
    variants = [v for c in categories for p in c.orderable for v in p.orderable]
    context = {"prices": base_prices(variants)}
    return Response(PreviewCategorySerializer(categories, many=True, context=context).data)
