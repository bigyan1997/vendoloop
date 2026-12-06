"""Catalog endpoints. Thin: check input, call a service, return the result.

Admin endpoints need a wholesaler owner or staff member with two-factor on (IsTenantAdmin).
The café endpoint (browse) needs an approved café. Everything is limited to the wholesaler
whose address the request came in on: another wholesaler's ids simply return 404.
"""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsApprovedCustomer, IsTenantAdmin
from accounts.throttling import ApplyUserThrottle

from . import importer, selectors, services
from .serializers import (
    BrowseCategorySerializer,
    CategorySerializer,
    NewProductSerializer,
    ProductSerializer,
    SupplierSerializer,
    VariantSerializer,
)

ADMIN = [IsAuthenticated, IsTenantAdmin]


class CatalogImportThrottle(ApplyUserThrottle):
    scope = "catalog_import_user"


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


@api_view(["GET", "PATCH"])
@permission_classes(ADMIN)
def category_detail_view(request, pk):
    category = get_object_or_404(selectors.categories_for_admin(request.tenant), pk=pk)
    if request.method == "PATCH":
        data = _validated(CategorySerializer, request, category)
        category = services.update_category(request, category, data)
    return _out(CategorySerializer, request, category)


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


# --- CSV import -----------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes(ADMIN)
def import_template_view(request):
    response = HttpResponse(importer.template_csv(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="vendoloop-products-template.csv"'
    return response


def _upload(request):
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError({"file": "Choose a CSV file to upload."})
    return upload


def _import(request, run, *, errors_status):
    try:
        result = run(_upload(request))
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
        request, lambda upload: importer.preview(request.tenant, upload), errors_status=200
    )


@api_view(["POST"])
@permission_classes(ADMIN)
@throttle_classes([CatalogImportThrottle])
def import_commit_view(request):
    """Step 2: upload the same file again to save it. All rows or nothing."""
    return _import(
        request, lambda upload: importer.commit(request, request.tenant, upload), errors_status=400
    )


# --- Café portal ----------------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsApprovedCustomer])
def browse_view(request):
    """Everything an approved café can order, grouped by category."""
    return Response(BrowseCategorySerializer(selectors.browse(request.tenant), many=True).data)
