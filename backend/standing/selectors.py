"""Reads for standing orders. Other apps call these, never the models directly."""

from django.db.models import Prefetch, QuerySet

from .models import StandingOrder, StandingOrderLine

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _with_lines(qs: QuerySet[StandingOrder]) -> QuerySet[StandingOrder]:
    lines = StandingOrderLine.objects.select_related("variant__product").order_by(
        "variant__product__name", "variant__name"
    )
    return qs.prefetch_related(Prefetch("lines", queryset=lines))


def for_customer(customer) -> QuerySet[StandingOrder]:
    return _with_lines(
        StandingOrder.objects.for_tenant(customer.tenant).filter(customer=customer)
    ).order_by("weekday")


def one_for_customer(customer, pk: int) -> StandingOrder | None:
    return for_customer(customer).filter(pk=pk).first()
