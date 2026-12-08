"""Standing orders ("Regular orders") API. Thin: validate -> call a service -> serialize.

Customers (approved, or staff viewing as one) manage their own; the wholesaler's team
manages any customer's from the admin. The customer is never taken from the request body.
"""

from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import IsApprovedCustomer, IsTenantAdmin
from accounts.selectors import customers_for_admin
from accounts.view_as import acting_customer
from catalog.selectors import orderable_variants
from orders.selectors import generated_orders, order_for_admin, order_for_customer
from orders.serializers import OrderSerializer

from . import selectors, services
from .serializers import StandingInSerializer, StandingOrderSerializer

CUSTOMER = [IsAuthenticated, IsApprovedCustomer]
ADMIN = [IsAuthenticated, IsTenantAdmin]


def _valid(request, *, creating: bool) -> dict:
    serializer = StandingInSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    if creating and "weekday" not in data:
        from rest_framework.exceptions import ValidationError

        raise ValidationError({"weekday": "Choose a day."})
    return data


def _payload(customer, standing_orders) -> list:
    orderable = set(orderable_variants(customer.tenant, customer).values_list("pk", flat=True))
    upcoming = {so.pk: list(generated_orders(so, upcoming=True)) for so in standing_orders}
    return StandingOrderSerializer(
        standing_orders, many=True, context={"orderable": orderable, "upcoming": upcoming}
    ).data


def _list(customer):
    return Response(
        {
            "standing_orders": _payload(customer, list(selectors.for_customer(customer))),
            "delivery_weekdays": customer.tenant.delivery_weekdays,
        }
    )


def _one(customer, standing_order, code=status.HTTP_200_OK):
    fresh = selectors.one_for_customer(customer, standing_order.pk)
    return Response(_payload(customer, [fresh])[0], status=code)


def _create(request, customer):
    data = _valid(request, creating=True)
    standing_order = services.create_standing_order(
        request, customer, weekday=data["weekday"], lines=data["lines"],
        reference=data["reference"], note=data["note"],
    )  # fmt: skip
    return _one(customer, standing_order, status.HTTP_201_CREATED)


def _change(request, customer, pk, action=None):
    standing_order = selectors.one_for_customer(customer, pk)
    if standing_order is None:
        raise NotFound()
    if action == "pause":
        standing_order = services.pause(request, standing_order)
    elif action == "resume":
        standing_order = services.resume(request, standing_order)
    elif request.method == "PUT":
        data = _valid(request, creating=False)
        standing_order = services.update_standing_order(
            request, standing_order, lines=data["lines"],
            reference=data["reference"], note=data["note"],
        )  # fmt: skip
    return _one(customer, standing_order)


# --- Customers -------------------------------------------------------------------------------


@api_view(["GET", "POST"])
@permission_classes(CUSTOMER)
def my_standing_orders_view(request):
    customer = acting_customer(request)
    if request.method == "POST":
        return _create(request, customer)
    return _list(customer)


@api_view(["GET", "PUT"])
@permission_classes(CUSTOMER)
def my_standing_order_view(request, pk):
    return _change(request, acting_customer(request), pk)


@api_view(["POST"])
@permission_classes(CUSTOMER)
def my_standing_action_view(request, pk, action):
    return _change(request, acting_customer(request), pk, action)


@api_view(["POST"])
@permission_classes(CUSTOMER)
def skip_my_order_view(request, number):
    """Skip one delivery of a regular order, until its first cutoff."""
    customer = acting_customer(request)
    order = order_for_customer(customer, number)
    if order is None:
        raise NotFound()
    services.skip_week(request, order, as_office=False)
    return Response(OrderSerializer(order_for_customer(customer, number)).data)


# --- The wholesaler's team ---------------------------------------------------------------------


def _admin_customer(request, customer_id):
    return get_object_or_404(customers_for_admin(request.tenant), pk=customer_id)


@api_view(["GET", "POST"])
@permission_classes(ADMIN)
def admin_standing_orders_view(request, customer_id):
    customer = _admin_customer(request, customer_id)
    if request.method == "POST":
        return _create(request, customer)
    return _list(customer)


@api_view(["GET", "PUT"])
@permission_classes(ADMIN)
def admin_standing_order_view(request, customer_id, pk):
    return _change(request, _admin_customer(request, customer_id), pk)


@api_view(["POST"])
@permission_classes(ADMIN)
def admin_standing_action_view(request, customer_id, pk, action):
    return _change(request, _admin_customer(request, customer_id), pk, action)


@api_view(["POST"])
@permission_classes(ADMIN)
def admin_skip_order_view(request, number):
    order = order_for_admin(request.tenant, number)
    if order is None:
        raise NotFound()
    services.skip_week(request, order, as_office=True)
    return Response(OrderSerializer(order_for_admin(request.tenant, number)).data)
