"""Standing orders: the nightly job, holidays, "every week" edits, pausing, skipping, the lock
job, and that one wholesaler never touches another's."""

from datetime import time, timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.test import RequestFactory

from accounts.tests.factories import CafeMembershipFactory
from catalog.tests.factories import CategoryFactory, VariantFactory
from common.time import sydney_now, sydney_today
from orders import services as order_services
from orders.models import Order
from orders.selectors import is_delivery_date
from standing import services
from standing.models import StandingOrderSkip
from standing.tasks import generate_standing_orders
from tenants.models import Tenant, TenantHoliday
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

TODAY = sydney_today()
YESTERDAY = sydney_now() - timedelta(days=1)
IN_3 = TODAY + timedelta(days=3)  # the regular day in these tests: also in 10 days


@pytest.fixture
def tenant():
    # Every day is a delivery day, and products close at 23:59 on the day itself, so nothing
    # in the next 14 days has reached its cutoff unless a test says so.
    return TenantFactory(
        delivery_weekdays=[0, 1, 2, 3, 4, 5, 6],
        default_cutoff_days_before=0,
        default_cutoff_time=time(23, 59),
    )


@pytest.fixture
def bread(tenant):
    category = CategoryFactory(tenant=tenant, name="Bread")
    return VariantFactory(
        product__category=category, product__name="Sourdough", sku="SD", base_price=Decimal("6.00")
    )


@pytest.fixture
def milk(tenant):
    category = CategoryFactory(tenant=tenant, name="Dairy")
    return VariantFactory(
        product__category=category, product__name="Milk", sku="MK", base_price=Decimal("3.00")
    )


@pytest.fixture
def buyer(tenant):
    membership = CafeMembershipFactory(customer__tenant=tenant, customer__status="approved")
    request = RequestFactory().post("/")
    request.user = membership.user
    return membership.customer, request


WEEKDAY = IN_3.weekday()


def regular(buyer, *lines, weekday=WEEKDAY):
    customer, request = buyer
    return services.create_standing_order(
        request,
        customer,
        weekday=weekday,
        lines=[{"variant": v.pk, "quantity": q} for v, q in lines],
        reference="PO-REG",
    )


def made(standing_order):
    return list(
        Order.objects.filter(standing_order=standing_order)
        .exclude(status="cancelled")
        .order_by("delivery_date")
    )


def live_lines(order):
    return {line.sku: line.quantity for line in order.lines.filter(removed_at__isnull=True)}


# --- Making orders ----------------------------------------------------------------------------


def test_setting_one_up_makes_the_next_two_weeks_of_orders(buyer, bread, milk):
    so = regular(buyer, (bread, 12), (milk, 6))

    orders = made(so)
    assert [o.delivery_date for o in orders] == [IN_3, IN_3 + timedelta(days=7)]
    first = orders[0]
    assert first.scheduled_for == IN_3
    assert first.placed_by_name == "Regular order" and first.placed_by is None
    assert first.reference == "PO-REG"
    assert live_lines(first) == {"SD": 12, "MK": 6}
    assert first.subtotal == Decimal("90.00")
    assert mail.outbox == []  # no email for every generated order


def test_the_job_can_run_again_without_making_doubles(buyer, tenant, bread):
    so = regular(buyer, (bread, 1))
    assert services.generate_for_tenant(tenant) == 0
    assert generate_standing_orders() == 0
    assert len(made(so)) == 2


def test_only_on_the_wholesalers_delivery_days(buyer, tenant, bread):
    tenant.delivery_weekdays = [w for w in range(7) if w != IN_3.weekday()]
    tenant.save()
    with pytest.raises(services.NotADeliveryWeekday):
        regular(buyer, (bread, 1))


def test_one_per_weekday(buyer, bread):
    regular(buyer, (bread, 1))
    with pytest.raises(services.AlreadyHaveThatDay):
        regular(buyer, (bread, 2))


def test_products_they_cant_order_are_refused_when_setting_up(buyer, bread):
    bread.is_active = False
    bread.save()
    with pytest.raises(services.ProductUnavailable):
        regular(buyer, (bread, 1))


def test_a_product_gone_since_is_left_out_and_the_customer_told(buyer, tenant, bread, milk):
    so = regular(buyer, (bread, 2), (milk, 1))
    Order.objects.filter(standing_order=so).update(status="cancelled")  # start again
    milk.is_active = False
    milk.save()
    mail.outbox.clear()

    services.generate_for(so)

    assert all(live_lines(o) == {"SD": 2} for o in made(so))
    assert len(mail.outbox) == 2
    assert "Milk" in mail.outbox[0].body


def test_nothing_left_means_no_order(buyer, bread):
    so = regular(buyer, (bread, 2))
    Order.objects.filter(standing_order=so).update(status="cancelled")
    bread.is_active = False
    bread.save()

    assert services.generate_for(so) == 0
    assert made(so) == []


def test_products_past_their_cutoff_are_left_out(buyer, tenant, bread, milk):
    milk.cutoff_days_before, milk.cutoff_time = 30, time(9, 0)  # always too late
    milk.save()
    so = regular(buyer, (bread, 1), (milk, 1))
    assert all(live_lines(o) == {"SD": 1} for o in made(so))


def test_below_the_minimum_is_made_anyway_and_flagged(buyer, tenant, bread):
    tenant.minimum_order = Decimal("100.00")
    tenant.save()
    so = regular(buyer, (bread, 1))
    assert all(o.below_minimum for o in made(so))


def test_paused_customers_get_no_orders(buyer, bread):
    customer, _ = buyer
    so = regular(buyer, (bread, 1))
    Order.objects.filter(standing_order=so).update(status="cancelled")
    customer.ordering_paused = True
    customer.save()
    assert services.generate_for(so) == 0


# --- Holidays ---------------------------------------------------------------------------------


def test_holiday_skips_the_delivery_by_default(buyer, tenant, bread):
    TenantHoliday.objects.create(tenant=tenant, date=IN_3, name="Closed")
    so = regular(buyer, (bread, 1))
    assert [o.delivery_date for o in made(so)] == [IN_3 + timedelta(days=7)]


def test_holiday_can_move_it_to_the_next_delivery_day(buyer, tenant, bread):
    tenant.holiday_rule = Tenant.HolidayRule.NEXT_DAY
    tenant.save()
    TenantHoliday.objects.create(tenant=tenant, date=IN_3, name="Closed")
    so = regular(buyer, (bread, 1))
    first = made(so)[0]
    assert first.scheduled_for == IN_3
    assert first.delivery_date == IN_3 + timedelta(days=1)


def test_holidays_also_close_normal_ordering(tenant):
    TenantHoliday.objects.create(tenant=tenant, date=IN_3)
    assert not is_delivery_date(tenant, IN_3)
    assert is_delivery_date(tenant, IN_3 + timedelta(days=1))


# --- Every week, this week, pause, skip ---------------------------------------------------------


def test_every_week_edit_updates_upcoming_orders(buyer, bread, milk):
    _, request = buyer
    so = regular(buyer, (bread, 12))
    services.update_standing_order(
        request,
        so,
        lines=[{"variant": bread.pk, "quantity": 10}, {"variant": milk.pk, "quantity": 4}],
        reference="",
        note="Back door",
    )
    for order in made(so):
        assert live_lines(order) == {"SD": 10, "MK": 4}
    so.refresh_from_db()
    assert so.note == "Back door"


def test_every_week_edit_never_touches_a_line_past_its_cutoff(buyer, bread, milk):
    _, request = buyer
    so = regular(buyer, (bread, 12), (milk, 2))
    milk.cutoff_days_before, milk.cutoff_time = 30, time(9, 0)
    milk.save()
    made(so)[0].lines.filter(sku="MK").update(lock_at=YESTERDAY)  # this line has locked
    services.update_standing_order(
        request, so, lines=[{"variant": bread.pk, "quantity": 5}], reference="", note=""
    )
    first = made(so)[0]
    assert live_lines(first) == {"SD": 5, "MK": 2}


def test_this_week_only_edit_leaves_the_template_alone(buyer, bread):
    customer, request = buyer
    so = regular(buyer, (bread, 12))
    order = made(so)[0]
    order_services.change_quantity(request, order, order.lines.get(), 3, as_office=False)
    assert so.lines.get().quantity == 12
    assert live_lines(made(so)[1]) == {"SD": 12}


def test_pausing_cancels_upcoming_orders_and_resuming_brings_them_back(buyer, bread):
    _, request = buyer
    so = regular(buyer, (bread, 1))
    so = services.pause(request, so)
    assert made(so) == []
    assert Order.objects.filter(standing_order=so, status="cancelled").count() == 2
    assert services.generate_for(so) == 0  # paused: nothing new

    services.resume(request, so)
    assert len(made(so)) == 2


def test_pausing_keeps_orders_that_have_reached_a_cutoff(buyer, bread):
    _, request = buyer
    so = regular(buyer, (bread, 1))
    first = made(so)[0]
    first.lines.update(lock_at=YESTERDAY)
    services.pause(request, so)
    assert made(so) == [first]


def test_customer_skips_a_week_and_it_isnt_made_again(buyer, bread):
    _, request = buyer
    so = regular(buyer, (bread, 1))
    first = made(so)[0]
    services.skip_week(request, first, as_office=False)

    services.generate_for(so)
    assert [o.delivery_date for o in made(so)] == [IN_3 + timedelta(days=7)]
    assert StandingOrderSkip.objects.filter(standing_order=so, scheduled_for=IN_3).exists()


def test_customer_cant_skip_after_the_cutoff(buyer, bread):
    _, request = buyer
    so = regular(buyer, (bread, 1))
    first = made(so)[0]
    first.lines.update(lock_at=YESTERDAY)
    with pytest.raises(services.TooLateToSkip):
        services.skip_week(request, first, as_office=False)


def test_office_cancelling_one_counts_as_a_skip(buyer, bread):
    _, request = buyer
    so = regular(buyer, (bread, 1))
    first = made(so)[0]
    order_services.cancel_order(request, first, reason="Closed for a function")

    services.generate_for(so)
    assert first.delivery_date not in [o.delivery_date for o in made(so)]


def test_ordinary_orders_cant_be_skipped(buyer, bread):
    customer, request = buyer
    order = order_services.place_order(
        request, customer, delivery_date=IN_3, lines=[{"variant": bread.pk, "quantity": 1}]
    )
    with pytest.raises(services.NotARegularOrder):
        services.skip_week(request, order, as_office=False)


# --- The lock job and tenant isolation ----------------------------------------------------------


def test_lock_job_saves_locked_status_only_when_due(buyer, tenant, bread):
    so = regular(buyer, (bread, 1))
    first, second = made(so)
    Order.objects.filter(pk=first.pk).update(locks_at=YESTERDAY)

    assert order_services.lock_due_orders(tenant) == 1
    first.refresh_from_db()
    second.refresh_from_db()
    assert (first.status, second.status) == ("locked", "submitted")


def test_one_wholesalers_job_never_touches_another(buyer, tenant, bread):
    so = regular(buyer, (bread, 1))
    Order.objects.filter(standing_order=so).update(status="cancelled")
    other = TenantFactory(delivery_weekdays=[0, 1, 2, 3, 4, 5, 6])

    assert services.generate_for_tenant(other) == 0
    assert made(so) == []
    Order.objects.filter(standing_order=so).update(locks_at=YESTERDAY)
    Order.objects.filter(standing_order=so).update(status="submitted")
    assert order_services.lock_due_orders(other) == 0
