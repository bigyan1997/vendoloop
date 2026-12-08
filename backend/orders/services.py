"""Writes and business rules for orders. Every rule is enforced here, never only in the UI.

Agreed rules (08/12/2026):
- Delivery on the wholesaler's delivery weekdays (Mon-Fri by default), up to 90 days ahead.
- A customer may place several orders for one delivery date; they're linked by
  (customer, date) and the minimum order applies to their total for that date (ex GST).
  The wholesaler sets the minimum; it can be changed for each customer (0 = none).
- Each line has its own cutoff (variant -> category -> wholesaler default). Before it, the
  customer can change the quantity or remove the line; after it they can't, and a product
  can't be added for that date any more.
- Customers can't cancel an order. They contact the wholesaler, whose owner or staff can.
- Office changes are allowed until the order is delivered or cancelled. Changes after a
  line's cutoff are flagged (changed_after_cutoff / late_removal) for production.
- Prices come from pricing.get_price at the line's quantity and are copied onto the line.
- Order numbers count up from 1001 for each wholesaler (tenants.services.take_order_number).
- Staff using "view as customer" follow the customer's rules and are recorded by name.
- Product options (catalog/options.py): every option must be chosen; the choice is copied
  onto the line. The same product with different choices makes separate lines, each priced
  at its own quantity.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from accounts import audit
from accounts.selectors import person_name
from accounts.services import ensure_can_place_orders
from catalog import options
from catalog.options import BadOptions, Chosen
from catalog.selectors import CUTOFF_RELATED, lock_at, orderable_variants
from common.errors import DomainError
from common.money import gst_amount, to_money
from common.time import sydney_now
from pricing.selectors import prices_for
from tenants.services import take_order_number

from . import emails, selectors, signals
from .models import MAX_QUANTITY, Order, OrderLine

MAX_LINES = 200


# --- Errors -----------------------------------------------------------------------------------


class OrderingPaused(DomainError):
    status_code = 403
    code = "ordering_paused"
    default_message = "Ordering is paused on your account. Please contact us."


class NotADeliveryDay(DomainError):
    code = "not_a_delivery_day"
    default_message = "Choose one of the delivery days offered."


class CutoffPassed(DomainError):
    code = "cutoff_passed"
    default_message = "The cutoff for this delivery date has passed."


class ProductUnavailable(DomainError):
    code = "product_unavailable"
    default_message = "Something in your order isn't available any more."


class BelowMinimum(DomainError):
    code = "below_minimum"


class BadLines(DomainError):
    code = "bad_lines"
    default_message = "Add at least one product."


class CannotCancel(DomainError):
    status_code = 403
    code = "cannot_cancel"


class OrderClosed(DomainError):
    code = "order_closed"
    default_message = "This order has been delivered or cancelled, so it can't be changed."


class NotDeliveredYet(DomainError):
    code = "not_delivery_day_yet"
    default_message = "An order can be marked delivered on or after its delivery date."


# --- Quote: prices, cutoffs and the minimum, without saving -----------------------------------


@dataclass
class QuoteLine:
    variant_id: int
    quantity: int
    variant: object | None = None
    unit_price: Decimal = Decimal("0.00")
    line_total: Decimal = Decimal("0.00")
    line_gst: Decimal = Decimal("0.00")
    lock_at: datetime | None = None
    problem: str = ""  # "", "unavailable", "options" or "cutoff"
    options: Chosen = ()  # as sent; once checked, in the product's order and spelling


@dataclass
class Quote:
    delivery_date: date
    lines: list[QuoteLine]
    subtotal: Decimal
    gst: Decimal
    total: Decimal
    other_orders_total: Decimal  # this customer's other open orders for the date
    minimum: Decimal
    shortfall: Decimal  # how much more is needed to reach the minimum (0 = fine)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems and self.shortfall == 0


Line = tuple[int, int, Chosen]  # (variant id, quantity, options chosen)


def _check_quantity(qty: int) -> None:
    if not 1 <= qty <= MAX_QUANTITY:
        raise BadLines(f"Quantities go from 1 to {MAX_QUANTITY:,}.")


def clean_lines(lines: list[dict]) -> list[Line]:
    """[(variant id, quantity, options)] with repeats merged. Raises BadLines/BadOptions."""
    merged: dict[tuple[int, Chosen], int] = defaultdict(int)
    for line in lines:
        merged[(line["variant"], options.key(line.get("options")))] += line["quantity"]
    if not merged:
        raise BadLines()
    if len(merged) > MAX_LINES:
        raise BadLines(f"Up to {MAX_LINES} products in one order.")
    for qty in merged.values():
        _check_quantity(qty)
    return [(variant_id, qty, chosen) for (variant_id, chosen), qty in merged.items()]


def _price(customer, items: list[tuple[object, int]]) -> dict[tuple[int, int], Decimal]:
    """{(variant id, quantity): unit price} at each line's own quantity (quantity breaks)."""
    by_qty: dict[int, list] = defaultdict(list)
    for variant, qty in items:
        by_qty[qty].append(variant)
    prices = {}
    for qty, variants in by_qty.items():
        for variant_id, price in prices_for(customer, variants, qty).items():
            prices[(variant_id, qty)] = price.unit_price
    return prices


def _merge_same(quoted: list[QuoteLine]) -> list[QuoteLine]:
    """Choices typed differently ("thin" / "Thin") can turn out the same once checked."""
    seen: dict[tuple[int, Chosen], QuoteLine] = {}
    out = []
    for q in quoted:
        if q.variant is not None and q.problem != "options":
            k = (q.variant_id, options.from_dict(options.as_dict(q.options)))
            if k in seen:
                seen[k].quantity += q.quantity
                _check_quantity(seen[k].quantity)
                continue
            seen[k] = q
        out.append(q)
    return out


def quote(customer, delivery_date: date, lines: list[Line], *, exclude=None) -> Quote:
    tenant = customer.tenant
    now = sydney_now()
    variants = {
        v.pk: v
        for v in orderable_variants(tenant, customer)
        .filter(pk__in=[line[0] for line in lines])
        .select_related(*CUTOFF_RELATED)
    }
    quoted = []
    for variant_id, qty, chosen in lines:
        q = QuoteLine(variant_id, qty, variants.get(variant_id), options=chosen)
        if q.variant is None:
            q.problem = "unavailable"
        else:
            q.lock_at = lock_at(q.variant, delivery_date)
            checked = options.check(q.variant.product.options, chosen)
            if checked is None:
                q.problem = "options"
            else:
                q.options = checked
                if q.lock_at <= now:
                    q.problem = "cutoff"
        quoted.append(q)
    quoted = _merge_same(quoted)

    priced = [(q.variant, q.quantity) for q in quoted if q.variant is not None]
    prices = _price(customer, priced) if priced else {}
    for q in quoted:
        if q.variant is not None:
            q.unit_price = prices[(q.variant_id, q.quantity)]
            q.line_total = to_money(q.unit_price * q.quantity)
            q.line_gst = gst_amount(q.line_total, q.variant.gst_applicable)

    counted = [q for q in quoted if not q.problem]
    subtotal = to_money(sum((q.line_total for q in counted), Decimal("0")))
    gst = to_money(sum((q.line_gst for q in counted), Decimal("0")))
    other = selectors.date_total(customer, delivery_date, exclude=exclude)
    minimum = selectors.minimum_order(customer)
    shortfall = max(Decimal("0.00"), minimum - other - subtotal) if minimum > 0 else Decimal("0")
    problems = sorted({q.problem for q in quoted if q.problem})
    return Quote(
        delivery_date, quoted, subtotal, gst, subtotal + gst, other, minimum,
        to_money(shortfall), problems,
    )  # fmt: skip


# --- Placing an order -------------------------------------------------------------------------


def _check_can_order(customer) -> None:
    """Approved and not on hold: the rule belongs to accounts (raises 403 not_approved or
    ordering_paused)."""
    ensure_can_place_orders(customer)


def _check_date(customer, delivery_date: date) -> None:
    if not selectors.is_delivery_date(customer.tenant, delivery_date):
        raise NotADeliveryDay()


def _names(lines: list[QuoteLine], problem: str) -> str:
    return ", ".join(line_name(q) for q in lines if q.problem == problem and q.variant)


def line_name(q: QuoteLine) -> str:
    """ "Sourdough (800g, Thin 14mm)": the product, its size and any choices."""
    extra = [q.variant.name] + ([options.label(options.as_dict(q.options))] if q.options else [])
    return f"{q.variant.product.name} ({', '.join(e for e in extra if e)})"


def _below_minimum(q: Quote) -> BelowMinimum:
    day = q.delivery_date.strftime("%a %d/%m/%Y")
    return BelowMinimum(
        f"Orders for {day} need to come to at least ${q.minimum:,.2f} before GST. "
        f"Add ${q.shortfall:,.2f} more."
    )


def _actor(request) -> tuple[str, bool]:
    """(name to show, placed by the wholesaler's staff?)"""
    from accounts import view_as

    return person_name(request.user), view_as.current(request) is not None


@transaction.atomic
def place_order(
    request,
    customer,
    *,
    delivery_date: date,
    lines: list[dict],
    reference: str = "",
    note: str = "",
) -> Order:
    _check_can_order(customer)
    _check_date(customer, delivery_date)
    q = quote(customer, delivery_date, clean_lines(lines))
    if "unavailable" in q.problems:
        raise ProductUnavailable(
            "Some products aren't available any more. Remove them from your cart and try again."
        )
    if "options" in q.problems:
        raise BadOptions(f"Choose the options for: {_names(q.lines, 'options')}.")
    if "cutoff" in q.problems:
        raise CutoffPassed(
            f"Too late for {delivery_date.strftime('%a %d/%m/%Y')}: {_names(q.lines, 'cutoff')}. "
            "Choose a later date or remove them."
        )
    if q.shortfall > 0:
        raise _below_minimum(q)

    tenant = customer.tenant
    name, by_staff = _actor(request)
    order = Order.objects.create(
        tenant=tenant,
        number=take_order_number(tenant),
        customer=customer,
        delivery_date=delivery_date,
        reference=reference.strip(),
        note=note.strip(),
        placed_by=request.user,
        placed_by_name=name,
        placed_by_staff=by_staff,
        subtotal=q.subtotal,
        gst=q.gst,
        total=q.total,
        payment_terms_days=selectors.payment_terms_days(customer),
        locks_at=max(line.lock_at for line in q.lines),
    )
    OrderLine.objects.bulk_create([_new_line(order, line) for line in q.lines])
    audit.record(
        "order.placed",
        tenant=tenant,
        actor=request.user,
        target=order,
        request=request,
        number=order.number,
        delivery_date=delivery_date.isoformat(),
        total=str(order.total),
        by_staff=by_staff,
    )
    transaction.on_commit(lambda: emails.order_placed(order.pk))
    return order


def _new_line(order: Order, q: QuoteLine) -> OrderLine:
    v = q.variant
    return OrderLine(
        tenant=order.tenant,
        order=order,
        variant=v,
        sku=v.sku,
        product_name=v.product.name,
        variant_name=v.name,
        options=options.as_dict(q.options),
        unit=v.unit,
        pack_size=v.pack_size,
        quantity=q.quantity,
        unit_price=q.unit_price,
        gst_applicable=v.gst_applicable,
        line_total=q.line_total,
        line_gst=q.line_gst,
        lock_at=q.lock_at,
    )


# --- Changing an order ------------------------------------------------------------------------


def _contact_text(tenant) -> str:
    parts = [p for p in (tenant.landing_phone, tenant.landing_email) if p]
    return f"{tenant.name}" + (f" ({' or '.join(parts)})" if parts else "")


def _recalculate(order: Order) -> None:
    lines = list(order.lines.filter(removed_at__isnull=True))
    order.subtotal = to_money(sum((line.line_total for line in lines), Decimal("0")))
    order.gst = to_money(sum((line.line_gst for line in lines), Decimal("0")))
    order.total = order.subtotal + order.gst
    order.locks_at = max(line.lock_at for line in lines)
    order.save(update_fields=["subtotal", "gst", "total", "locks_at", "updated_at"])


def _check_open(order: Order) -> None:
    if not order.is_open:
        raise OrderClosed()


def _check_customer_change(order: Order, line_lock: datetime | None) -> None:
    """The customer's own rules (also for staff viewing as the customer)."""
    _check_open(order)
    if order.customer.ordering_paused:
        raise OrderingPaused("Ordering is paused on your account, so orders can't be changed.")
    if line_lock is not None and line_lock <= sydney_now():
        raise CutoffPassed(
            "The cutoff for this product has passed, so it can't be changed. "
            f"Please contact {_contact_text(order.tenant)}."
        )


def _check_minimum_after(order: Order) -> None:
    minimum = selectors.minimum_order(order.customer)
    if minimum <= 0:
        return
    total = selectors.date_total(order.customer, order.delivery_date)
    if total < minimum:
        day = order.delivery_date.strftime("%a %d/%m/%Y")
        raise BelowMinimum(
            f"That would take your orders for {day} below the ${minimum:,.2f} minimum (before "
            f"GST). Please contact {_contact_text(order.tenant)} if you need to change it."
        )


def _reprice(order: Order, line: OrderLine, quantity: int) -> None:
    variant = line.variant
    unit_price = prices_for(order.customer, [variant], quantity)[variant.pk].unit_price
    line.quantity = quantity
    line.unit_price = unit_price
    line.line_total = to_money(unit_price * quantity)
    line.line_gst = gst_amount(line.line_total, line.gst_applicable)


def _record_change(request, order: Order, action: str, as_office: bool, **data) -> None:
    audit.record(
        action,
        tenant=order.tenant,
        actor=request.user,
        target=order,
        request=request,
        number=order.number,
        by_office=as_office,
        **data,
    )


@transaction.atomic
def change_quantity(
    request, order: Order, line: OrderLine, quantity: int, *, as_office: bool
) -> Order:
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not 1 <= quantity <= MAX_QUANTITY:
        raise BadLines(f"Quantities go from 1 to {MAX_QUANTITY:,}.")
    if as_office:
        _check_open(order)
    else:
        _check_customer_change(order, line.lock_at)
    old = line.quantity
    if old == quantity:
        return order
    if not as_office and quantity > old:
        still_orderable = orderable_variants(order.tenant, order.customer).filter(
            pk=line.variant_id
        )
        if not still_orderable.exists():
            raise ProductUnavailable(
                "This product isn't available any more, so you can't add more."
            )
    _reprice(order, line, quantity)
    if as_office and line.lock_at <= sydney_now():
        line.changed_after_cutoff = True
    line.save()
    _recalculate(order)
    if not as_office:
        _check_minimum_after(order)
    _record_change(
        request, order, "order.line_changed", as_office, sku=line.sku, quantity=[old, quantity]
    )
    return order


@transaction.atomic
def remove_line(request, order: Order, line: OrderLine, *, as_office: bool) -> Order:
    order = Order.objects.select_for_update().get(pk=order.pk)
    if as_office:
        _check_open(order)
    else:
        _check_customer_change(order, line.lock_at)
    if order.lines.filter(removed_at__isnull=True).exclude(pk=line.pk).count() == 0:
        if as_office:
            raise CannotCancel("That's the last product on the order. Cancel the order instead.")
        raise CannotCancel(
            f"That's the last product on this order. To cancel the order, please contact "
            f"{_contact_text(order.tenant)}."
        )
    line.removed_at = timezone.now()
    line.removed_by = request.user
    line.late_removal = line.lock_at <= sydney_now()
    line.save(update_fields=["removed_at", "removed_by", "late_removal", "updated_at"])
    _recalculate(order)
    if not as_office:
        _check_minimum_after(order)
    _record_change(
        request, order, "order.line_removed", as_office, sku=line.sku, late=line.late_removal
    )
    return order


@transaction.atomic
def add_line(
    request,
    order: Order,
    variant_id: int,
    quantity: int,
    *,
    as_office: bool,
    chosen: Chosen = (),
) -> Order:
    """Add a product to an existing order (or more of one already on it, same choices)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    customer = order.customer
    q = quote(customer, order.delivery_date, [(variant_id, quantity, chosen)], exclude=order)
    line_q = q.lines[0]
    if line_q.problem == "unavailable":
        raise ProductUnavailable("That product isn't available for this customer.")
    if line_q.problem == "options":
        raise BadOptions(f"Choose the options for {line_q.variant.product.name}.")
    if as_office:
        _check_open(order)
    else:
        _check_customer_change(order, line_q.lock_at)
    existing = order.lines.filter(
        removed_at__isnull=True, variant_id=variant_id, options=options.as_dict(line_q.options)
    ).first()
    if existing is not None:
        return change_quantity(
            request, order, existing, existing.quantity + quantity, as_office=as_office
        )
    _check_quantity(quantity)
    line = _new_line(order, line_q)
    line.changed_after_cutoff = as_office and line_q.problem == "cutoff"
    line.save()
    _recalculate(order)
    _record_change(request, order, "order.line_added", as_office, sku=line.sku, quantity=quantity)
    return order


# --- The office: cancel and deliver -----------------------------------------------------------


@transaction.atomic
def cancel_order(
    request, order: Order, *, reason: str, source: str = "office", notify: bool = True
) -> Order:
    """Cancel an order. The office does this; regular orders also do it when a customer skips
    a week or pauses (source "skip" / "pause", and no email: they did it themselves).
    `request` is None for jobs."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    _check_open(order)
    user = request.user if request is not None else None
    order.status = Order.Status.CANCELLED
    order.cancelled_at = timezone.now()
    order.cancelled_by = user if user is not None and user.is_authenticated else None
    order.cancel_reason = reason.strip()
    order.save(
        update_fields=["status", "cancelled_at", "cancelled_by", "cancel_reason", "updated_at"]
    )
    audit.record(
        "order.cancelled",
        tenant=order.tenant,
        actor=user,
        target=order,
        request=request,
        number=order.number,
        by_office=source == "office",
        source=source,
        reason=order.cancel_reason,
    )
    signals.order_cancelled.send(sender=Order, order=order, source=source)
    if notify:
        transaction.on_commit(lambda: emails.order_cancelled(order.pk))
    return order


@transaction.atomic
def mark_delivered(request, order: Order) -> Order:
    from common.time import sydney_today

    order = Order.objects.select_for_update().get(pk=order.pk)
    _check_open(order)
    if order.delivery_date > sydney_today():
        raise NotDeliveredYet()
    order.status = Order.Status.DELIVERED
    order.delivered_at = timezone.now()
    order.delivered_by = request.user
    order.save(update_fields=["status", "delivered_at", "delivered_by", "updated_at"])
    _record_change(request, order, "order.delivered", True)
    return order


# --- Orders made from standing orders ("regular orders") ---------------------------------------
#
# Called by the standing module (its nightly job and template edits). Different rules from a
# customer placing an order, agreed 08/12/2026:
# - Products that can't be ordered any more, or whose cutoff has passed, are left out (the
#   standing module tells the customer); if nothing is left, no order is made.
# - Below the minimum: made anyway and flagged (below_minimum) for the office.
# - Never touch a line after its cutoff.


@dataclass
class Generated:
    order: Order | None
    unavailable: list[QuoteLine]  # left out: can't be ordered any more, or options changed


def _flag_minimum(order: Order) -> None:
    minimum = selectors.minimum_order(order.customer)
    below = minimum > 0 and selectors.date_total(order.customer, order.delivery_date) < minimum
    if below != order.below_minimum:
        order.below_minimum = below
        order.save(update_fields=["below_minimum", "updated_at"])


@transaction.atomic
def create_generated_order(
    standing_order, *, scheduled_for: date, delivery_date: date, lines: list[Line]
) -> Generated:
    customer = standing_order.customer
    q = quote(customer, delivery_date, lines)
    keep = [line for line in q.lines if not line.problem]
    unavailable = [line for line in q.lines if line.problem in ("unavailable", "options")]
    if not keep:
        return Generated(None, unavailable)
    tenant = customer.tenant
    order = Order.objects.create(
        tenant=tenant,
        number=take_order_number(tenant),
        customer=customer,
        delivery_date=delivery_date,
        reference=standing_order.reference,
        note=standing_order.note,
        placed_by=None,
        placed_by_name="Regular order",
        placed_by_staff=False,
        subtotal=q.subtotal,
        gst=q.gst,
        total=q.total,
        payment_terms_days=selectors.payment_terms_days(customer),
        locks_at=max(line.lock_at for line in keep),
        standing_order=standing_order,
        scheduled_for=scheduled_for,
    )
    OrderLine.objects.bulk_create([_new_line(order, line) for line in keep])
    _flag_minimum(order)
    audit.record(
        "order.generated",
        tenant=tenant,
        target=order,
        number=order.number,
        delivery_date=delivery_date.isoformat(),
        total=str(order.total),
        left_out=[line.variant_id for line in unavailable],
    )
    return Generated(order, unavailable)


@transaction.atomic
def sync_generated_order(order: Order, lines: list[Line]) -> Order | None:
    """Bring a generated order in line with its edited template ("every week"). Lines past
    their cutoff stay exactly as they are. Returns None if the order ended up cancelled
    (nothing left on it)."""
    order = Order.objects.select_for_update().get(pk=order.pk)
    if not order.is_open:
        return order
    now = sydney_now()
    wanted = {(vid, options.from_dict(options.as_dict(ch))): qty for vid, qty, ch in lines}
    live = {
        (line.variant_id, options.from_dict(line.options)): line
        for line in order.lines.filter(removed_at__isnull=True)
    }
    changed = False
    for k, line in live.items():
        if line.lock_at <= now:
            continue
        if k not in wanted:
            line.removed_at = timezone.now()
            line.save(update_fields=["removed_at", "updated_at"])
            changed = True
        elif wanted[k] != line.quantity:
            _reprice(order, line, wanted[k])
            line.save()
            changed = True
    new = [
        (vid, qty, ch)
        for vid, qty, ch in lines
        if (vid, options.from_dict(options.as_dict(ch))) not in live
    ]
    if new:
        q = quote(order.customer, order.delivery_date, new, exclude=order)
        for line_q in q.lines:
            if not line_q.problem:
                _new_line(order, line_q).save()
                changed = True
    if not changed:
        return order
    if not order.lines.filter(removed_at__isnull=True).exists():
        cancel_order(
            None, order, reason="Regular order changed: nothing left for this day.",
            source="template", notify=False,
        )  # fmt: skip
        return None
    _recalculate(order)
    _flag_minimum(order)
    audit.record("order.synced", tenant=order.tenant, target=order, number=order.number)
    return order


def lock_due_orders(tenant) -> int:
    """Save "Locked" on orders whose cutoffs have all passed. Safe to run any time, as often
    as you like. TODO(phase2): build the supplier production lists here too."""
    return (
        Order.objects.for_tenant(tenant)
        .filter(status=Order.Status.SUBMITTED, locks_at__lte=sydney_now())
        .update(status=Order.Status.LOCKED, updated_at=timezone.now())
    )
