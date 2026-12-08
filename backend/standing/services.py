"""Writes and business rules for standing orders ("Regular orders" on screen).

Agreed rules (08/12/2026):
- One regular order per customer per weekday, on one of the wholesaler's delivery weekdays.
- Every night (1:00 am Sydney) the job makes real orders for the next 14 days. It's safe to
  run any number of times: one order per regular order per day (database constraint).
- Products that can't be ordered any more are left out and the customer gets an email; if
  nothing is left, no order is made that day. Products past their cutoff are left out.
- Below the minimum order: made anyway and flagged to the office (orders.below_minimum).
- Holidays: the wholesaler's rule skips that delivery or moves it to the next delivery day.
- "Every week" edits change the template; generated orders follow it for every line that
  hasn't reached its cutoff. Locked lines never change.
- Pausing makes no new orders and cancels upcoming ones that haven't reached any cutoff.
  Nothing is deleted. Resuming makes them again.
- A customer can skip one week, until that order's earliest cutoff. The office can skip
  (cancel) any open one. Skipped weeks aren't made again.
- No email for each generated order (too noisy): they show in My orders.
"""

from dataclasses import dataclass
from datetime import date, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts import audit
from accounts.selectors import person_name
from accounts.services import ensure_can_place_orders
from catalog import options
from catalog.selectors import orderable_variants
from common.errors import DomainError
from common.time import sydney_now, sydney_today
from orders import services as order_services
from orders.selectors import generated_orders
from orders.services import Line
from tenants.selectors import holiday_dates

from . import emails
from .models import MAX_LINES, MAX_QUANTITY, StandingOrder, StandingOrderLine, StandingOrderSkip
from .selectors import WEEKDAYS

GENERATE_DAYS = 14

# --- Errors -----------------------------------------------------------------------------------


class NotADeliveryWeekday(DomainError):
    code = "not_a_delivery_weekday"
    default_message = "Choose one of the wholesaler's delivery days."


class AlreadyHaveThatDay(DomainError):
    code = "standing_day_taken"
    default_message = "You already have a regular order for that day. Change that one instead."


class BadStandingLines(DomainError):
    code = "bad_lines"
    default_message = "Add at least one product."


class ProductUnavailable(DomainError):
    code = "product_unavailable"
    default_message = "Some products aren't available to order."


class NotARegularOrder(DomainError):
    code = "not_a_regular_order"
    default_message = "Only orders made from a regular order can be skipped."


class TooLateToSkip(DomainError):
    code = "cutoff_passed"
    default_message = "The cutoff for this delivery has passed, so it can't be skipped."


# --- Setting up and changing the template -----------------------------------------------------


def _clean_lines(customer, lines: list[dict]) -> list[Line]:
    """[(variant id, quantity, options)]: repeats merged, options checked against the product
    (in its order and spelling)."""
    raw: dict[tuple[int, options.Chosen], int] = {}
    for line in lines:
        k = (line["variant"], options.key(line.get("options")))
        raw[k] = raw.get(k, 0) + line["quantity"]
    if not raw:
        raise BadStandingLines()
    if len(raw) > MAX_LINES:
        raise BadStandingLines(f"Up to {MAX_LINES} products in a regular order.")
    products = {
        v.pk: v.product
        for v in orderable_variants(customer.tenant, customer)
        .filter(pk__in={vid for vid, _ in raw})
        .select_related("product")
    }
    if {vid for vid, _ in raw} - set(products):
        raise ProductUnavailable()
    merged: dict[tuple[int, options.Chosen], int] = {}
    for (vid, chosen), qty in raw.items():
        checked = options.check(products[vid].options, chosen)
        if checked is None:
            raise options.BadOptions(f"Choose the options for {products[vid].name}.")
        k = (vid, checked)
        merged[k] = merged.get(k, 0) + qty
    if any(not 1 <= qty <= MAX_QUANTITY for qty in merged.values()):
        raise BadStandingLines(f"Quantities go from 1 to {MAX_QUANTITY:,}.")
    return [(vid, qty, checked) for (vid, checked), qty in merged.items()]


def _save_lines(standing_order: StandingOrder, lines: list[Line]) -> None:
    # The template's lines are simply replaced: past orders keep their own copies.
    standing_order.lines.all().delete()
    StandingOrderLine.objects.bulk_create(
        [
            StandingOrderLine(
                tenant=standing_order.tenant,
                standing_order=standing_order,
                variant_id=variant_id,
                options=options.as_dict(chosen),
                quantity=qty,
            )
            for variant_id, qty, chosen in lines
        ]
    )


def _record(request, action: str, standing_order: StandingOrder, **data) -> None:
    audit.record(
        action,
        tenant=standing_order.tenant,
        actor=request.user if request is not None else None,
        target=standing_order,
        request=request,
        customer=standing_order.customer_id,
        weekday=standing_order.weekday,
        **data,
    )


@transaction.atomic
def create_standing_order(
    request, customer, *, weekday: int, lines: list[dict], reference: str = "", note: str = ""
) -> StandingOrder:
    ensure_can_place_orders(customer)
    tenant = customer.tenant
    if weekday not in tenant.delivery_weekdays:
        raise NotADeliveryWeekday()
    clean = _clean_lines(customer, lines)
    if StandingOrder.objects.for_tenant(tenant).filter(customer=customer, weekday=weekday).exists():
        raise AlreadyHaveThatDay()
    standing_order = StandingOrder.objects.create(
        tenant=tenant,
        customer=customer,
        weekday=weekday,
        reference=reference.strip(),
        note=note.strip(),
        created_by=request.user,
    )
    _save_lines(standing_order, clean)
    _record(request, "standing.created", standing_order, by=person_name(request.user))
    generate_for(standing_order)
    return standing_order


@transaction.atomic
def update_standing_order(
    request, standing_order: StandingOrder, *, lines: list[dict], reference: str, note: str
) -> StandingOrder:
    """ "Every week": change the template, then every upcoming order made from it that hasn't
    reached its cutoff follows."""
    standing_order = StandingOrder.objects.select_for_update().get(pk=standing_order.pk)
    customer = standing_order.customer
    ensure_can_place_orders(customer)
    clean = _clean_lines(customer, lines)
    _save_lines(standing_order, clean)
    standing_order.reference = reference.strip()
    standing_order.note = note.strip()
    standing_order.save(update_fields=["reference", "note", "updated_at"])
    if standing_order.is_active:
        for order in generated_orders(standing_order, upcoming=True):
            order_services.sync_generated_order(order, clean)
        generate_for(standing_order)
    _record(request, "standing.changed", standing_order, lines=len(clean))
    return standing_order


@transaction.atomic
def pause(request, standing_order: StandingOrder) -> StandingOrder:
    standing_order = StandingOrder.objects.select_for_update().get(pk=standing_order.pk)
    if not standing_order.is_active:
        return standing_order
    standing_order.paused_at = timezone.now()
    standing_order.paused_by = request.user
    standing_order.save(update_fields=["paused_at", "paused_by", "updated_at"])
    now = sydney_now()
    cancelled = 0
    for order in generated_orders(standing_order, upcoming=True):
        # Only orders no cutoff has reached: anything already locked still goes out.
        if order.earliest_lock > now:
            order_services.cancel_order(
                request, order, reason="Regular order paused.", source="pause", notify=False
            )
            cancelled += 1
    _record(request, "standing.paused", standing_order, cancelled=cancelled)
    return standing_order


@transaction.atomic
def resume(request, standing_order: StandingOrder) -> StandingOrder:
    standing_order = StandingOrder.objects.select_for_update().get(pk=standing_order.pk)
    if standing_order.is_active:
        return standing_order
    ensure_can_place_orders(standing_order.customer)
    standing_order.paused_at = None
    standing_order.paused_by = None
    standing_order.save(update_fields=["paused_at", "paused_by", "updated_at"])
    _record(request, "standing.resumed", standing_order)
    generate_for(standing_order)
    return standing_order


@transaction.atomic
def skip_week(request, order, *, as_office: bool):
    """Skip one delivery of a regular order. Customers can until its earliest cutoff."""
    if order.standing_order_id is None:
        raise NotARegularOrder()
    if not as_office:
        ensure_can_place_orders(order.customer)
        if order.earliest_lock <= sydney_now():
            raise TooLateToSkip()
    order = order_services.cancel_order(
        request,
        order,
        reason="Skipped this week." if not as_office else "Skipped this week by the office.",
        source="skip",
        notify=as_office,
    )
    remember_skip(order, user=request.user)
    return order


def remember_skip(order, *, user=None) -> None:
    """So the nightly job doesn't make this week's order again."""
    StandingOrderSkip.objects.get_or_create(
        tenant=order.tenant,
        standing_order_id=order.standing_order_id,
        scheduled_for=order.scheduled_for,
        defaults={"created_by": user if user is not None and user.is_authenticated else None},
    )


# --- The nightly job --------------------------------------------------------------------------


@dataclass
class Planned:
    scheduled_for: date
    delivery_date: date


def plan_dates(standing_order: StandingOrder, today: date) -> list[Planned]:
    """The days in the next 14 that this regular order should have an order for, after
    holidays. Days before tomorrow are never planned (their cutoffs have passed)."""
    tenant = standing_order.tenant
    start, end = today + timedelta(days=1), today + timedelta(days=GENERATE_DAYS)
    holidays = holiday_dates(tenant, start, end + timedelta(days=14))
    planned = []
    day = start
    while day <= end:
        if day.weekday() == standing_order.weekday and day.weekday() in tenant.delivery_weekdays:
            if day not in holidays:
                planned.append(Planned(day, day))
            elif tenant.holiday_rule == tenant.HolidayRule.NEXT_DAY:
                moved = _next_delivery_day(tenant, day, holidays)
                if moved is not None:
                    planned.append(Planned(day, moved))
        day += timedelta(days=1)
    return planned


def _next_delivery_day(tenant, after: date, holidays: set[date]) -> date | None:
    day = after + timedelta(days=1)
    for _ in range(14):
        if day.weekday() in tenant.delivery_weekdays and day not in holidays:
            return day
        day += timedelta(days=1)
    return None


def generate_for(standing_order: StandingOrder, *, today: date | None = None) -> int:
    """Make any missing orders for the next 14 days. Returns how many were made."""
    if not standing_order.is_active or not standing_order.customer.can_order:
        return 0
    if standing_order.customer.ordering_paused:
        return 0
    today = today or sydney_today()
    template = list(standing_order.lines.select_related("variant__product"))
    if not template:
        return 0
    lines = [(line.variant_id, line.quantity, options.from_dict(line.options)) for line in template]
    names_by_id = {
        line.variant_id: f"{line.variant.product.name} ({line.variant.name})" for line in template
    }
    taken = set(
        generated_orders(standing_order, include_cancelled=False).values_list(
            "scheduled_for", flat=True
        )
    )
    skipped = set(standing_order.skips.values_list("scheduled_for", flat=True))
    made = 0
    for plan in plan_dates(standing_order, today):
        if plan.scheduled_for in taken or plan.scheduled_for in skipped:
            continue
        try:
            with transaction.atomic():
                result = order_services.create_generated_order(
                    standing_order,
                    scheduled_for=plan.scheduled_for,
                    delivery_date=plan.delivery_date,
                    lines=lines,
                )
        except IntegrityError:
            continue  # made at the same moment by another run: fine
        if result.unavailable:
            names = [names_by_id[q.variant_id] for q in result.unavailable]
            order_id = result.order.pk if result.order else None
            transaction.on_commit(
                lambda so=standing_order.pk, d=plan.delivery_date, n=names, o=order_id: (
                    emails.products_left_out(so, d, n, o)
                )
            )
        if result.order is not None:
            made += 1
    return made


def generate_for_tenant(tenant, *, today: date | None = None) -> int:
    made = 0
    for standing_order in (
        StandingOrder.objects.for_tenant(tenant)
        .filter(paused_at__isnull=True)
        .select_related("customer", "tenant")
    ):
        made += generate_for(standing_order, today=today)
    return made


def weekday_name(weekday: int) -> str:
    return WEEKDAYS[weekday]
