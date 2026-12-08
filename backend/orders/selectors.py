"""Reads. Other apps (production, delivery, the dashboard) call these, never the models."""

from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, Prefetch, Q, QuerySet, Sum

from common.time import sydney_datetime, sydney_now, sydney_today
from tenants.models import Tenant
from tenants.selectors import holiday_dates

from .models import Order, OrderLine

OPEN = [Order.Status.SUBMITTED, Order.Status.LOCKED]
MAX_DAYS_AHEAD = 90


def _with_lines(orders: QuerySet[Order]) -> QuerySet[Order]:
    active = OrderLine.objects.filter(removed_at__isnull=True)
    return orders.select_related("customer").prefetch_related(
        Prefetch("lines", queryset=active, to_attr="active_lines"),
        Prefetch(
            "lines",
            queryset=OrderLine.objects.filter(removed_at__isnull=False),
            to_attr="removed_lines",
        ),
    )


# --- Ordering terms ---------------------------------------------------------------------------


def minimum_order(customer) -> Decimal:
    """Ex GST, for one delivery date. The customer's own minimum, else the wholesaler's."""
    if customer.minimum_order_override is not None:
        return customer.minimum_order_override
    return customer.tenant.minimum_order


def payment_terms_days(customer) -> int:
    if customer.payment_terms_days_override is not None:
        return customer.payment_terms_days_override
    return customer.tenant.payment_terms_days


def delivery_dates(tenant: Tenant, *, count: int = 12) -> list[date]:
    """The next `count` delivery days from today (Sydney), on the wholesaler's weekdays and
    not on their holidays. Whether a product can still make a date depends on its cutoff
    (checked per line)."""
    days, day = [], sydney_today()
    last = day + timedelta(days=MAX_DAYS_AHEAD)
    holidays = holiday_dates(tenant, day, last)
    while len(days) < count and day <= last:
        if day.weekday() in tenant.delivery_weekdays and day not in holidays:
            days.append(day)
        day += timedelta(days=1)
    return days


def order_by(tenant: Tenant, day: date):
    """When most products close for a delivery day: the wholesaler's default cutoff. Some
    products or categories need more notice; each line's own cutoff is what's enforced."""
    return sydney_datetime(
        day - timedelta(days=tenant.default_cutoff_days_before), tenant.default_cutoff_time
    )


def is_delivery_date(tenant: Tenant, day: date) -> bool:
    today = sydney_today()
    return (
        today <= day <= today + timedelta(days=MAX_DAYS_AHEAD)
        and day.weekday() in tenant.delivery_weekdays
        and not holiday_dates(tenant, day, day)
    )


def date_total(customer, day: date, *, exclude: Order | None = None) -> Decimal:
    """What this customer's open orders for a delivery date add up to (ex GST)."""
    orders = Order.objects.for_tenant(customer.tenant).filter(
        customer=customer, delivery_date=day, status__in=OPEN
    )
    if exclude is not None:
        orders = orders.exclude(pk=exclude.pk)
    return orders.aggregate(total=Sum("subtotal"))["total"] or Decimal("0.00")


def date_totals(customer, days: list[date]) -> dict[date, Decimal]:
    rows = (
        Order.objects.for_tenant(customer.tenant)
        .filter(customer=customer, delivery_date__in=days, status__in=OPEN)
        .values("delivery_date")
        .annotate(total=Sum("subtotal"))
    )
    return {r["delivery_date"]: r["total"] for r in rows}


# --- Customers --------------------------------------------------------------------------------


def orders_for_customer(customer, *, upcoming: bool | None = None) -> QuerySet[Order]:
    orders = Order.objects.for_tenant(customer.tenant).filter(customer=customer)
    today = sydney_today()
    if upcoming is True:
        orders = orders.filter(delivery_date__gte=today).exclude(status=Order.Status.DELIVERED)
        orders = orders.order_by("delivery_date", "number")
    elif upcoming is False:
        orders = orders.filter(Q(delivery_date__lt=today) | Q(status=Order.Status.DELIVERED))
    return _with_lines(orders)


USUALS_WEEKS = 12


def usuals(customer, *, limit: int = 12) -> list[dict]:
    """What this customer orders most often (last 12 weeks), with the quantity they ordered
    last time: the "Order again" row. Only their own orders; cancelled orders and removed
    lines don't count. Whether each product can still be ordered is for the caller to check."""
    since = sydney_today() - timedelta(weeks=USUALS_WEEKS)
    lines = (
        OrderLine.objects.for_tenant(customer.tenant)
        .filter(
            order__customer=customer,
            order__delivery_date__gte=since,
            removed_at__isnull=True,
        )
        .exclude(order__status=Order.Status.CANCELLED)
        .order_by("-order__delivery_date", "-order__number")
        .values_list("variant_id", "options", "quantity")
    )
    found: dict[tuple, dict] = {}
    for variant_id, chosen, quantity in lines[:2000]:
        k = (variant_id, tuple(sorted((chosen or {}).items())))
        if k in found:
            found[k]["times"] += 1
        else:  # newest first, so the first one seen is the last quantity ordered
            found[k] = {
                "variant": variant_id, "options": chosen or {}, "quantity": quantity, "times": 1,
            }  # fmt: skip
    ranked = sorted(found.values(), key=lambda u: -u["times"])  # stable: ties stay newest first
    return ranked[:limit]


def order_for_customer(customer, number: int) -> Order | None:
    return orders_for_customer(customer).filter(number=number).first()


# --- Wholesaler admin -------------------------------------------------------------------------


def orders_for_admin(
    tenant: Tenant,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    status: str = "",
    customer_id: int | None = None,
    search: str = "",
) -> QuerySet[Order]:
    orders = Order.objects.for_tenant(tenant)
    if date_from:
        orders = orders.filter(delivery_date__gte=date_from)
    if date_to:
        orders = orders.filter(delivery_date__lte=date_to)
    now = sydney_now()
    if status == "submitted":  # still open to changes
        orders = orders.filter(status=Order.Status.SUBMITTED, locks_at__gt=now)
    elif status == "locked":
        orders = orders.filter(
            Q(status=Order.Status.LOCKED) | Q(status=Order.Status.SUBMITTED, locks_at__lte=now)
        )
    elif status in (Order.Status.DELIVERED, Order.Status.CANCELLED):
        orders = orders.filter(status=status)
    elif status == "open":
        orders = orders.filter(status__in=OPEN)
    if customer_id:
        orders = orders.filter(customer_id=customer_id)
    search = search.strip().lstrip("#")
    if search:
        match = Q(customer__business_name__icontains=search) | Q(reference__icontains=search)
        if search.isdigit():
            match |= Q(number=int(search))
        orders = orders.filter(match)
    return _with_lines(orders)


def order_for_admin(tenant: Tenant, number: int) -> Order | None:
    return orders_for_admin(tenant).filter(number=number).first()


def same_delivery(order: Order) -> QuerySet[Order]:
    """The customer's other orders for the same delivery date (linked: one delivery)."""
    return (
        Order.objects.for_tenant(order.tenant)
        .filter(customer=order.customer, delivery_date=order.delivery_date)
        .exclude(pk=order.pk)
        .order_by("number")
    )


def order_summary(tenant: Tenant) -> dict:
    """For the admin dashboard: open orders for today and tomorrow, and all upcoming."""
    today = sydney_today()
    open_orders = Order.objects.for_tenant(tenant).filter(status__in=OPEN)

    def day(d: date) -> dict:
        row = open_orders.filter(delivery_date=d).aggregate(
            orders=Count("id"), customers=Count("customer", distinct=True), total=Sum("subtotal")
        )
        return {"date": d.isoformat(), **row, "total": row["total"] or Decimal("0.00")}

    upcoming = open_orders.filter(delivery_date__gte=today).count()
    return {"today": day(today), "tomorrow": day(today + timedelta(days=1)), "upcoming": upcoming}


def customer_order_stats(customer) -> dict:
    orders = Order.objects.for_tenant(customer.tenant).filter(customer=customer)
    last = orders.exclude(status=Order.Status.CANCELLED).order_by("-created_at").first()
    return {
        "count": orders.exclude(status=Order.Status.CANCELLED).count(),
        "last_ordered_at": last.created_at if last else None,
    }


def generated_orders(standing_order, *, upcoming: bool = False, include_cancelled: bool = True):
    """Orders made from one standing order. upcoming = open ones from today on."""
    orders = Order.objects.for_tenant(standing_order.tenant).filter(standing_order=standing_order)
    if upcoming:
        orders = orders.filter(
            delivery_date__gte=sydney_today(),
            status__in=[Order.Status.SUBMITTED, Order.Status.LOCKED],
        )
    elif not include_cancelled:
        orders = orders.exclude(status=Order.Status.CANCELLED)
    return orders.prefetch_related("lines").order_by("delivery_date")
