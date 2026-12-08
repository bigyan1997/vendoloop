"""Order endpoints. Views stay thin: check who's asking, validate, call a service."""

from datetime import date

from django.utils.dateparse import parse_date
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsApprovedCustomer, IsTenantAdmin
from accounts.throttling import ApplyUserThrottle
from accounts.view_as import acting_customer
from catalog import options

from . import selectors, services
from .models import OrderLine
from .serializers import (
    CancelSerializer,
    LineInSerializer,
    OrderListSerializer,
    OrderSerializer,
    PlaceOrderSerializer,
    QuantitySerializer,
    QuoteInSerializer,
    QuoteSerializer,
)

CUSTOMER = [IsAuthenticated, IsApprovedCustomer]
ADMIN = [IsAuthenticated, IsTenantAdmin]
ADMIN_LIST_LIMIT = 500


class PlaceOrderThrottle(ApplyUserThrottle):
    """Per person: placing orders (reading the list isn't limited)."""

    scope = "order_place_user"

    def allow_request(self, request, view):
        return request.method != "POST" or super().allow_request(request, view)


class QuoteThrottle(ApplyUserThrottle):
    scope = "order_quote_user"


def _valid(serializer_class, request):
    serializer = serializer_class(data=request.data)
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data


def _line(order, line_id) -> OrderLine:
    line = next((x for x in order.active_lines if x.pk == line_id), None)
    if line is None:
        raise NotFound("That line isn't on this order.")
    return line


def _fresh(order, as_admin: bool):
    """Re-read the order with its lines after a change."""
    if as_admin:
        return selectors.order_for_admin(order.tenant, order.number)
    return selectors.order_for_customer(order.customer, order.number)


# --- Customers (and staff viewing as a customer) ----------------------------------------------


@api_view(["GET"])
@permission_classes(CUSTOMER)
def checkout_view(request):
    """What the cart needs: delivery dates, the minimum, payment terms, how to cancel."""
    customer = acting_customer(request)
    tenant = request.tenant
    days = selectors.delivery_dates(tenant)
    totals = selectors.date_totals(customer, days)
    return Response(
        {
            "delivery_dates": [
                {
                    "date": d.isoformat(),
                    "ordered_total": str(totals.get(d, "0.00")),
                    "order_by": selectors.order_by(tenant, d).isoformat(),
                }
                for d in days
            ],
            "minimum_order": str(selectors.minimum_order(customer)),
            "payment_terms_days": selectors.payment_terms_days(customer),
            "ordering_paused": customer.ordering_paused,
            "contact": {
                "name": tenant.name,
                "phone": tenant.landing_phone,
                "email": tenant.landing_email,
            },
        }
    )


@api_view(["GET"])
@permission_classes(CUSTOMER)
def usuals_view(request):
    """The customer's usual products and last quantities, for "Order again"."""
    return Response(selectors.usuals(acting_customer(request)))


@api_view(["POST"])
@permission_classes(CUSTOMER)
@throttle_classes([QuoteThrottle])
def quote_view(request):
    """Price a cart for a date without saving anything."""
    customer = acting_customer(request)
    data = _valid(QuoteInSerializer, request)
    if not data["lines"]:
        return Response({"lines": [], "subtotal": "0.00", "gst": "0.00", "total": "0.00"})
    lines = services.clean_lines(data["lines"])
    return Response(QuoteSerializer(services.quote(customer, data["delivery_date"], lines)).data)


@api_view(["GET", "POST"])
@permission_classes(CUSTOMER)
@throttle_classes([PlaceOrderThrottle])
def my_orders_view(request):
    customer = acting_customer(request)
    if request.method == "POST":
        data = _valid(PlaceOrderSerializer, request)
        order = services.place_order(request, customer, **data)
        order = selectors.order_for_customer(customer, order.number)
        return Response(OrderSerializer(order).data, status=status.HTTP_201_CREATED)
    which = request.query_params.get("show", "upcoming")
    orders = selectors.orders_for_customer(customer, upcoming=which != "past")[:200]
    return Response(OrderListSerializer(orders, many=True).data)


def _my_order(request, number):
    order = selectors.order_for_customer(acting_customer(request), number)
    if order is None:
        raise NotFound("Order not found.")
    return order


@api_view(["GET"])
@permission_classes(CUSTOMER)
def my_order_view(request, number):
    return Response(OrderSerializer(_my_order(request, number)).data)


@api_view(["PATCH", "DELETE"])
@permission_classes(CUSTOMER)
def my_order_line_view(request, number, line_id):
    order = _my_order(request, number)
    line = _line(order, line_id)
    if request.method == "DELETE":
        services.remove_line(request, order, line, as_office=False)
    else:
        quantity = _valid(QuantitySerializer, request)["quantity"]
        services.change_quantity(request, order, line, quantity, as_office=False)
    return Response(OrderSerializer(_fresh(order, False)).data)


# --- Wholesaler admin -------------------------------------------------------------------------


def _date(value: str | None, name: str) -> date | None:
    if not value:
        return None
    parsed = parse_date(value)
    if parsed is None:
        raise ValidationError({name: "Use a date like 2026-12-09."})
    return parsed


@api_view(["GET"])
@permission_classes(ADMIN)
def admin_orders_view(request):
    p = request.query_params
    customer = p.get("customer")
    orders = selectors.orders_for_admin(
        request.tenant,
        date_from=_date(p.get("from"), "from"),
        date_to=_date(p.get("to"), "to"),
        status=p.get("status", ""),
        customer_id=int(customer) if customer and customer.isdigit() else None,
        search=p.get("search", "")[:100],
    )
    if p.get("sort") == "upcoming":
        orders = orders.order_by("delivery_date", "customer__business_name", "number")
    orders = list(orders[: ADMIN_LIST_LIMIT + 1])
    return Response(
        {
            "results": OrderListSerializer(orders[:ADMIN_LIST_LIMIT], many=True).data,
            "truncated": len(orders) > ADMIN_LIST_LIMIT,
        }
    )


@api_view(["GET"])
@permission_classes(ADMIN)
def admin_summary_view(request):
    summary = selectors.order_summary(request.tenant)
    for key in ("today", "tomorrow"):  # money goes out as exact strings, like everywhere else
        summary[key]["total"] = f"{summary[key]['total']:.2f}"
    return Response(summary)


def _admin_order(request, number):
    order = selectors.order_for_admin(request.tenant, number)
    if order is None:
        raise NotFound("Order not found.")
    return order


@api_view(["GET"])
@permission_classes(ADMIN)
def admin_order_view(request, number):
    return Response(OrderSerializer(_admin_order(request, number)).data)


@api_view(["POST"])
@permission_classes(ADMIN)
def admin_add_line_view(request, number):
    order = _admin_order(request, number)
    data = _valid(LineInSerializer, request)
    services.add_line(
        request,
        order,
        data["variant"],
        data["quantity"],
        as_office=True,
        chosen=options.key(data["options"]),
    )
    return Response(OrderSerializer(_fresh(order, True)).data)


@api_view(["PATCH", "DELETE"])
@permission_classes(ADMIN)
def admin_line_view(request, number, line_id):
    order = _admin_order(request, number)
    line = _line(order, line_id)
    if request.method == "DELETE":
        services.remove_line(request, order, line, as_office=True)
    else:
        quantity = _valid(QuantitySerializer, request)["quantity"]
        services.change_quantity(request, order, line, quantity, as_office=True)
    return Response(OrderSerializer(_fresh(order, True)).data)


@api_view(["POST"])
@permission_classes(ADMIN)
def admin_cancel_view(request, number):
    order = _admin_order(request, number)
    reason = _valid(CancelSerializer, request)["reason"]
    services.cancel_order(request, order, reason=reason)
    return Response(OrderSerializer(_fresh(order, True)).data)


@api_view(["POST"])
@permission_classes(ADMIN)
def admin_delivered_view(request, number):
    order = _admin_order(request, number)
    services.mark_delivered(request, order)
    return Response(OrderSerializer(_fresh(order, True)).data)
