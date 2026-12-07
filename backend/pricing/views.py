"""Pricing endpoints (wholesaler admin). Thin: check input, call a service, return the result.

All need a wholesaler owner or staff member with two-factor on (IsTenantAdmin), and every
lookup is limited to the wholesaler whose address the request came in on: another
wholesaler's ids simply return 404. Cafés see their prices through catalog/browse.
"""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsTenantAdmin
from accounts.selectors import customers_for_admin
from accounts.throttling import ApplyUserThrottle

from . import importer, selectors, services
from .serializers import (
    AssignPricingSerializer,
    GroupSerializer,
    OverridePriceSerializer,
    OverrideSerializer,
    PriceListItemSerializer,
    PriceListSerializer,
    QuoteQuerySerializer,
    SetBreaksSerializer,
    price_data,
)

ADMIN = [IsAuthenticated, IsTenantAdmin]


class PricingImportThrottle(ApplyUserThrottle):
    scope = "catalog_import_user"  # same budget as the product import


def _context(request) -> dict:
    return {"request": request, "tenant": request.tenant}


def _valid(serializer_class, request, data=None, **kwargs):
    serializer = serializer_class(
        data=request.data if data is None else data, context=_context(request), **kwargs
    )
    serializer.is_valid(raise_exception=True)
    return serializer


# --- Price lists ----------------------------------------------------------------------------


def _price_list(request, pk):
    return get_object_or_404(selectors.any_price_list(request.tenant), pk=pk)


def _reload(request, price_list):
    """Fresh copy with its counts, for the response."""
    return _price_list(request, price_list.pk)


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def price_list_list_view(request):
    """GET ?archived=1 for archived lists."""
    if request.method == "POST":
        data = _valid(PriceListSerializer, request).validated_data
        price_list = services.create_price_list(request, request.tenant, name=data["name"])
        return Response(
            PriceListSerializer(_reload(request, price_list)).data, status=status.HTTP_201_CREATED
        )
    lists = selectors.price_lists_for_admin(
        request.tenant, archived=request.query_params.get("archived") == "1"
    )
    return Response(PriceListSerializer(lists, many=True).data)


@api_view(["GET", "PATCH"])
@permission_classes(ADMIN)
def price_list_detail_view(request, pk):
    price_list = _price_list(request, pk)
    if request.method == "PATCH":
        data = _valid(PriceListSerializer, request, partial=True).validated_data
        if "name" in data:
            services.rename_price_list(request, price_list, name=data["name"])
        price_list = _reload(request, price_list)
    return Response(PriceListSerializer(price_list).data)


@api_view(["POST"])
@permission_classes(ADMIN)
def price_list_archive_view(request, pk):
    price_list = services.archive_price_list(request, _price_list(request, pk))
    return Response(PriceListSerializer(_reload(request, price_list)).data)


@api_view(["POST"])
@permission_classes(ADMIN)
def price_list_restore_view(request, pk):
    price_list = services.restore_price_list(request, _price_list(request, pk))
    return Response(PriceListSerializer(_reload(request, price_list)).data)


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def price_list_items_view(request, pk):
    """GET: every break on the list. POST: replace the breaks of the variants sent."""
    price_list = _price_list(request, pk)
    if request.method == "POST":
        changes = _valid(SetBreaksSerializer, request).to_changes()
        result = services.set_breaks(request, price_list, changes)
        return Response(result)
    items = selectors.price_list_items(price_list)
    return Response(PriceListItemSerializer(items, many=True).data)


# --- Price list CSV import ------------------------------------------------------------------


@api_view(["GET"])
@permission_classes(ADMIN)
def import_template_view(request):
    response = HttpResponse(importer.template_csv(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="vendoloop-price-list-template.csv"'
    return response


def _import(request, pk, run, *, errors_status):
    price_list = _price_list(request, pk)
    if price_list.archived_at is not None:
        raise services.PriceListArchived()
    upload = request.FILES.get("file")
    if upload is None:
        raise ValidationError({"file": "Choose a CSV file to upload."})
    try:
        result = run(price_list, upload)
    except importer.ImportFileError as error:
        return Response({"detail": str(error), "code": "import_file_error"}, status=400)
    if not result["can_import"]:
        return Response({**result, "code": "import_has_errors"}, status=errors_status)
    return Response(result)


@api_view(["POST"])
@permission_classes(ADMIN)
@throttle_classes([PricingImportThrottle])
def import_preview_view(request, pk):
    """Step 1: upload the file, get back what would change and any errors. Nothing is saved."""
    return _import(request, pk, importer.preview, errors_status=200)


@api_view(["POST"])
@permission_classes(ADMIN)
@throttle_classes([PricingImportThrottle])
def import_commit_view(request, pk):
    """Step 2: upload the same file again to save it. All rows or nothing."""
    return _import(
        request,
        pk,
        lambda price_list, upload: importer.commit(request, price_list, upload),
        errors_status=400,
    )


# --- Customer groups ------------------------------------------------------------------------


def _group(request, pk):
    return get_object_or_404(selectors.groups_for_admin(request.tenant), pk=pk)


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def group_list_view(request):
    if request.method == "POST":
        data = _valid(GroupSerializer, request).validated_data
        group = services.create_group(request, request.tenant, **data)
        return Response(
            GroupSerializer(_group(request, group.pk)).data, status=status.HTTP_201_CREATED
        )
    return Response(GroupSerializer(selectors.groups_for_admin(request.tenant), many=True).data)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes(ADMIN)
def group_detail_view(request, pk):
    group = _group(request, pk)
    if request.method == "DELETE":
        services.delete_group(request, group)
        return Response(status=status.HTTP_204_NO_CONTENT)
    if request.method == "PATCH":
        data = _valid(GroupSerializer, request, partial=True).validated_data
        group = _group(request, services.update_group(request, group, data).pk)
    return Response(GroupSerializer(group).data)


# --- Cafés ----------------------------------------------------------------------------------


def _customer(request, pk):
    return get_object_or_404(customers_for_admin(request.tenant), pk=pk)


def _customer_rows(tenant, customers) -> list[dict]:
    ids = [c.pk for c in customers]
    pricing = selectors.pricing_by_customer(tenant, ids)
    counts = selectors.override_counts(tenant, ids)
    rows = []
    for customer in customers:
        row = pricing.get(customer.pk)
        price_list = row.price_list if row else None
        group = row.group if row else None
        rows.append(
            {
                "id": customer.pk,
                "business_name": customer.business_name,
                "suburb": customer.suburb,
                "status": customer.status,
                "price_list": (
                    {
                        "id": price_list.pk,
                        "name": price_list.name,
                        "archived": price_list.archived_at is not None,
                    }
                    if price_list
                    else None
                ),
                "group": (
                    {
                        "id": group.pk,
                        "name": group.name,
                        "discount_percent": str(group.discount_percent),
                    }
                    if group
                    else None
                ),
                "override_count": counts.get(customer.pk, 0),
            }
        )
    return rows


@api_view(["GET"])
@permission_classes(ADMIN)
def customer_list_view(request):
    """Every café with its price list, group and number of own prices."""
    customers = list(customers_for_admin(request.tenant))
    # TODO(phase1): pagination once lists get long.
    return Response(_customer_rows(request.tenant, customers))


@api_view(["GET", "PATCH"])
@permission_classes(ADMIN)
def customer_detail_view(request, pk):
    customer = _customer(request, pk)
    if request.method == "PATCH":
        data = _valid(AssignPricingSerializer, request).validated_data
        services.set_customer_pricing(request, customer, **data)
    return Response(_customer_rows(request.tenant, [customer])[0])


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def override_list_view(request, pk):
    """A café's own prices. POST sets one (or changes it, if the variant already has one)."""
    customer = _customer(request, pk)
    if request.method == "POST":
        data = _valid(OverrideSerializer, request).validated_data
        override = services.set_override(request, customer, data["variant"], price=data["price"])
        override = get_object_or_404(selectors.overrides_for(customer), pk=override.pk)
        return Response(OverrideSerializer(override).data, status=status.HTTP_201_CREATED)
    return Response(OverrideSerializer(selectors.overrides_for(customer), many=True).data)


@api_view(["PATCH", "DELETE"])
@permission_classes(ADMIN)
def override_detail_view(request, pk):
    override = get_object_or_404(selectors.any_override(request.tenant), pk=pk)
    if request.method == "DELETE":
        services.delete_override(request, override)
        return Response(status=status.HTTP_204_NO_CONTENT)
    price = _valid(OverridePriceSerializer, request).validated_data["price"]
    override = services.set_override(request, override.customer, override.variant, price=price)
    return Response(OverrideSerializer(override).data)


@api_view(["GET"])
@permission_classes(ADMIN)
def quote_view(request, pk):
    """ "What would this café pay?" GET ?variant=<id>&qty=<n>. Shows the price and where it
    came from, so the team can check a café's setup."""
    customer = _customer(request, pk)
    query = _valid(QuoteQuerySerializer, request, data=request.query_params).validated_data
    price = selectors.get_price(customer, query["variant"], query["qty"])
    return Response({**price_data(price), "qty": query["qty"]})
