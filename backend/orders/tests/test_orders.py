"""Orders: placing, prices, GST, cutoffs, the minimum per delivery date, numbering, changes,
who can see what, and what only the office can do."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail

from accounts.models import AuditEvent, Role
from accounts.tests.factories import TEST_PASSWORD, CafeMembershipFactory
from accounts.tests.helpers import login
from catalog.models import PrivacyGroup
from catalog.tests.factories import CategoryFactory, VariantFactory
from catalog.tests.helpers import Api, staff_api
from common.time import sydney_now, sydney_today
from orders.models import Order, OrderLine
from pricing.tests.factories import CustomerPricingFactory, PriceListFactory, PriceListItemFactory
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

ORDERS = "/api/v1/orders/"
QUOTE = "/api/v1/orders/quote"
CHECKOUT = "/api/v1/orders/checkout"
ADMIN = "/api/v1/orders/admin"


@pytest.fixture
def tenant():
    # Every day is a delivery day in these tests, so dates are easy to pick.
    return TenantFactory(
        delivery_weekdays=[0, 1, 2, 3, 4, 5, 6], orders_email="orders@harbour.test"
    )


@pytest.fixture
def bread(tenant):
    category = CategoryFactory(tenant=tenant, name="Bread")
    return VariantFactory(
        product__category=category,
        product__name="Sourdough",
        name="800g",
        sku="SD-800",
        base_price=Decimal("6.50"),
        gst_applicable=False,
    )


@pytest.fixture
def cake(tenant):
    category = CategoryFactory(tenant=tenant, name="Cakes")
    return VariantFactory(
        product__category=category,
        product__name="Banana bread",
        name="Slab",
        sku="BB-1",
        base_price=Decimal("3.33"),
        gst_applicable=True,
    )


class Buyer:
    """A signed-in person ordering for one customer."""

    def __init__(self, client, tenant, **customer):
        membership = CafeMembershipFactory(
            customer__tenant=tenant, customer__status="approved", **customer
        )
        self.customer, self.user = membership.customer, membership.user
        r = login(client, tenant, self.user.email, TEST_PASSWORD)
        assert r.status_code == 200, r.json()
        self.api = Api(client, tenant, r.json()["access"])


@pytest.fixture
def buyer(client, tenant):
    return Buyer(client, tenant)


def day(n: int) -> str:
    return (sydney_today() + timedelta(days=n)).isoformat()


def order(api, *lines, when=7, **extra):
    data = {
        "delivery_date": day(when),
        "lines": [{"variant": v.pk, "quantity": q} for v, q in lines],
        **extra,
    }
    return api.post(ORDERS, data)


# --- Placing an order -------------------------------------------------------------------------


def test_placing_an_order_prices_and_numbers_it(buyer, tenant, bread, cake):
    r = order(buyer.api, (bread, 3), (cake, 3), reference="PO-77", note="Back door please")
    assert r.status_code == 201, r.json()
    data = r.json()
    assert data["number"] == 1001
    assert data["status"] == "submitted"
    lines = {line["sku"]: line for line in data["lines"]}
    assert lines["SD-800"]["unit_price"] == "6.50"
    assert lines["SD-800"]["line_total"] == "19.50"
    assert lines["SD-800"]["line_gst"] == "0.00"  # GST-free
    assert lines["BB-1"]["line_total"] == "9.99"
    assert lines["BB-1"]["line_gst"] == "1.00"  # 10% of 9.99, rounded per line
    assert (data["subtotal"], data["gst"], data["total"]) == ("29.49", "1.00", "30.49")
    assert data["reference"] == "PO-77" and data["note"] == "Back door please"
    assert data["placed_by_name"] and data["placed_by_staff"] is False
    assert data["payment_terms_days"] == 14
    assert AuditEvent.objects.filter(action="order.placed", tenant=tenant).exists()


def test_order_emails_go_to_the_customer_and_the_office(buyer, bread):
    order(buyer.api, (bread, 1))
    to = {tuple(m.to): m.subject for m in mail.outbox}
    assert to[(buyer.user.email,)].startswith("Order #1001 received")
    assert to[("orders@harbour.test",)].startswith("New order #1001 from")


def test_numbers_count_up_per_wholesaler(client, buyer, tenant, bread):
    assert order(buyer.api, (bread, 1)).json()["number"] == 1001
    assert order(buyer.api, (bread, 1), when=8).json()["number"] == 1002
    other = TenantFactory(delivery_weekdays=[0, 1, 2, 3, 4, 5, 6])
    theirs = VariantFactory(product__category=CategoryFactory(tenant=other))
    assert order(Buyer(client, other).api, (theirs, 1)).json()["number"] == 1001


def test_prices_use_the_customers_price_list_and_quantity_breaks(buyer, tenant, bread):
    price_list = PriceListFactory(tenant=tenant)
    PriceListItemFactory(price_list=price_list, variant=bread, min_qty=1, price=Decimal("6.00"))
    PriceListItemFactory(price_list=price_list, variant=bread, min_qty=10, price=Decimal("5.40"))
    CustomerPricingFactory(customer=buyer.customer, price_list=price_list)
    line = order(buyer.api, (bread, 12)).json()["lines"][0]
    assert (line["unit_price"], line["line_total"]) == ("5.40", "64.80")
    # The price is copied: changing the list later doesn't change the order.
    price_list.items.update(price=Decimal("9.99"))
    assert OrderLine.objects.get().unit_price == Decimal("5.40")


def test_repeated_products_are_merged(buyer, bread):
    data = order(buyer.api, (bread, 2), (bread, 3)).json()
    assert [(line["sku"], line["quantity"]) for line in data["lines"]] == [("SD-800", 5)]


@pytest.mark.parametrize("when", [-1, 91])
def test_dates_must_be_from_today_to_90_days_ahead(buyer, bread, when):
    r = order(buyer.api, (bread, 1), when=when)
    assert r.status_code == 400 and r.json()["code"] == "not_a_delivery_day"


def test_only_the_wholesalers_delivery_days(buyer, tenant, bread):
    target = sydney_today() + timedelta(days=7)
    tenant.delivery_weekdays = [d for d in range(7) if d != target.weekday()]
    tenant.save()
    r = order(buyer.api, (bread, 1))
    assert r.status_code == 400 and r.json()["code"] == "not_a_delivery_day"


def test_too_late_for_a_product_and_no_number_is_used(buyer, tenant, bread, cake):
    bread.cutoff_days_before, bread.cutoff_time = 10, sydney_now().time()  # 10 days before
    bread.save()
    r = order(buyer.api, (bread, 1), (cake, 1))
    assert r.status_code == 400 and r.json()["code"] == "cutoff_passed"
    assert "Sourdough (800g)" in r.json()["detail"]
    assert not Order.objects.exists()
    assert order(buyer.api, (cake, 1)).json()["number"] == 1001  # no gap


def test_hidden_or_restricted_products_cant_be_ordered(buyer, tenant, bread, cake):
    bread.product.is_active = False
    bread.product.save()
    cake.product.privacy_groups.add(PrivacyGroup.objects.create(tenant=tenant, name="Hotels"))
    for variant in (bread, cake):
        r = order(buyer.api, (variant, 1))
        assert r.status_code == 400 and r.json()["code"] == "product_unavailable"


def test_another_wholesalers_product_cant_be_ordered(buyer):
    theirs = VariantFactory(product__category=CategoryFactory(tenant=TenantFactory()))
    r = order(buyer.api, (theirs, 1))
    assert r.status_code == 400 and r.json()["code"] == "product_unavailable"


@pytest.mark.parametrize("qty", [0, 10000])
def test_quantities_are_checked(buyer, bread, qty):
    assert order(buyer.api, (bread, qty)).status_code == 400


def test_an_empty_order_is_refused(buyer):
    assert order(buyer.api).status_code == 400


# --- The minimum order (per delivery date, ex GST) --------------------------------------------


def test_minimum_applies_to_the_days_total(buyer, tenant, bread):
    tenant.minimum_order = Decimal("50.00")
    tenant.save()
    r = order(buyer.api, (bread, 5))  # $32.50
    assert r.status_code == 400 and r.json()["code"] == "below_minimum"
    assert "$50.00" in r.json()["detail"] and "Add $17.50 more" in r.json()["detail"]
    assert order(buyer.api, (bread, 8)).status_code == 201  # $52.00
    # A top-up for the same date counts the first order too.
    assert order(buyer.api, (bread, 1)).status_code == 201
    # A different date starts from zero.
    assert order(buyer.api, (bread, 1), when=8).json()["code"] == "below_minimum"


def test_the_minimum_can_be_changed_for_one_customer(buyer, tenant, bread):
    tenant.minimum_order = Decimal("50.00")
    tenant.save()
    buyer.customer.minimum_order_override = Decimal("0.00")
    buyer.customer.save()
    assert order(buyer.api, (bread, 1)).status_code == 201
    buyer.customer.minimum_order_override = Decimal("500.00")
    buyer.customer.payment_terms_days_override = 7
    buyer.customer.save()
    r = order(buyer.api, (bread, 70), when=8)  # $455
    assert r.json()["code"] == "below_minimum"
    assert order(buyer.api, (bread, 80), when=8).json()["payment_terms_days"] == 7


def test_quote_shows_prices_problems_and_shortfall_without_saving(buyer, tenant, bread):
    tenant.minimum_order = Decimal("20.00")
    tenant.save()
    gone = VariantFactory(product__category=CategoryFactory(tenant=tenant), is_active=False)
    r = buyer.api.post(
        QUOTE,
        {
            "delivery_date": day(7),
            "lines": [{"variant": bread.pk, "quantity": 2}, {"variant": gone.pk, "quantity": 1}],
        },
    )
    data = r.json()
    assert data["subtotal"] == "13.00" and data["shortfall"] == "7.00"
    assert [line["problem"] for line in data["lines"]] == ["", "unavailable"]
    assert data["ok"] is False and not Order.objects.exists()


def test_checkout_lists_delivery_days_and_terms(buyer, tenant):
    tenant.delivery_weekdays = [0]  # Mondays only
    tenant.landing_phone = "02 9123 4567"
    tenant.save()
    data = buyer.api.get(CHECKOUT).json()
    assert len(data["delivery_dates"]) == 12
    from datetime import date

    assert all(date.fromisoformat(d["date"]).weekday() == 0 for d in data["delivery_dates"])
    assert data["contact"]["phone"] == "02 9123 4567"
    assert data["payment_terms_days"] == 14 and data["minimum_order"] == "0.00"


# --- Who may order ------------------------------------------------------------------------------


def test_paused_customers_cant_order(buyer, bread):
    buyer.customer.ordering_paused = True
    buyer.customer.save()
    r = order(buyer.api, (bread, 1))
    assert r.status_code == 403 and r.json()["code"] == "ordering_paused"


def test_pending_customers_and_signed_out_people_cant_order(client, tenant, bread):
    membership = CafeMembershipFactory(customer__tenant=tenant, customer__status="pending")
    r = login(client, tenant, membership.user.email, TEST_PASSWORD)
    api = Api(client, tenant, r.json()["access"])
    assert order(api, (bread, 1)).status_code == 403
    client.logout()
    anon = client.post(
        ORDERS, {}, content_type="application/json", HTTP_HOST=f"{tenant.slug}.localhost"
    )
    assert anon.status_code == 401


def test_staff_viewing_as_a_customer_order_under_their_own_name(client, tenant, bread):
    buyer_customer = CafeMembershipFactory(customer__tenant=tenant, customer__status="approved")
    admin = staff_api(client, tenant)
    token = admin.post(f"/api/v1/accounts/customers/{buyer_customer.customer.id}/view-as").json()[
        "token"
    ]
    admin.headers = {**admin.headers, "HTTP_X_VIEW_AS": token}
    data = order(admin, (bread, 1)).json()
    assert data["placed_by_staff"] is True
    assert Order.objects.get().customer == buyer_customer.customer
    # Same rules as the customer: the cutoff still applies.
    bread.cutoff_days_before, bread.cutoff_time = 10, sydney_now().time()
    bread.save()
    assert order(admin, (bread, 1)).json()["code"] == "cutoff_passed"


# --- Seeing orders ------------------------------------------------------------------------------


def test_customers_only_see_their_own_orders(client, tenant, bread):
    a = Buyer(client, tenant)
    number = order(a.api, (bread, 1)).json()["number"]
    b = Buyer(client, tenant)
    assert b.api.get(f"{ORDERS}{number}").status_code == 404
    assert b.api.get(ORDERS).json() == []
    assert [o["number"] for o in a.api.get(ORDERS).json()] == [number]


def test_another_wholesaler_never_sees_the_order(client, buyer, bread):
    number = order(buyer.api, (bread, 1)).json()["number"]
    other_admin = staff_api(client, TenantFactory())
    assert other_admin.get(f"{ADMIN}/{number}").status_code == 404
    assert other_admin.get(ADMIN).json()["results"] == []


def test_customers_cant_use_the_admin_side(buyer, bread):
    number = order(buyer.api, (bread, 1)).json()["number"]
    assert buyer.api.get(ADMIN).status_code == 403
    assert buyer.api.post(f"{ADMIN}/{number}/cancel", {"reason": "x"}).status_code == 403


def test_past_and_upcoming(buyer, bread):
    number = order(buyer.api, (bread, 1)).json()["number"]
    Order.objects.filter(number=number).update(status=Order.Status.DELIVERED)
    assert buyer.api.get(ORDERS).json() == []
    assert [o["number"] for o in buyer.api.get(ORDERS, show="past").json()] == [number]


def test_orders_for_the_same_date_are_linked(buyer, bread):
    first = order(buyer.api, (bread, 1)).json()["number"]
    second = order(buyer.api, (bread, 2)).json()
    assert [o["number"] for o in second["same_delivery"]] == [first]


# --- Customer changes -----------------------------------------------------------------------------


def _line(data):
    return data["lines"][0]["id"]


def test_customer_changes_quantity_before_the_cutoff_and_is_repriced(buyer, tenant, bread):
    price_list = PriceListFactory(tenant=tenant)
    PriceListItemFactory(price_list=price_list, variant=bread, min_qty=10, price=Decimal("5.00"))
    CustomerPricingFactory(customer=buyer.customer, price_list=price_list)
    data = order(buyer.api, (bread, 2)).json()
    assert data["lines"][0]["can_change"] is True
    r = buyer.api.patch(f"{ORDERS}{data['number']}/lines/{_line(data)}", {"quantity": 10})
    assert r.status_code == 200, r.json()
    assert r.json()["lines"][0]["unit_price"] == "5.00" and r.json()["subtotal"] == "50.00"


def test_customer_cant_change_after_the_products_cutoff(buyer, bread):
    data = order(buyer.api, (bread, 2)).json()
    OrderLine.objects.update(lock_at=sydney_now() - timedelta(minutes=1))
    url = f"{ORDERS}{data['number']}/lines/{_line(data)}"
    r = buyer.api.patch(url, {"quantity": 5})
    assert r.status_code == 400 and r.json()["code"] == "cutoff_passed"
    assert buyer.api.delete(url).json()["code"] == "cutoff_passed"
    assert buyer.api.get(f"{ORDERS}{data['number']}").json()["lines"][0]["can_change"] is False


def test_customer_cant_cancel_by_removing_the_last_product(buyer, tenant, bread):
    tenant.landing_phone = "02 9123 4567"
    tenant.save()
    data = order(buyer.api, (bread, 2)).json()
    r = buyer.api.delete(f"{ORDERS}{data['number']}/lines/{_line(data)}")
    assert r.status_code == 403 and r.json()["code"] == "cannot_cancel"
    assert "02 9123 4567" in r.json()["detail"]


def test_customer_removes_one_of_several_products(buyer, bread, cake):
    data = order(buyer.api, (bread, 2), (cake, 1)).json()
    cake_line = next(line for line in data["lines"] if line["sku"] == "BB-1")
    r = buyer.api.delete(f"{ORDERS}{data['number']}/lines/{cake_line['id']}")
    assert r.status_code == 200 and [line["sku"] for line in r.json()["lines"]] == ["SD-800"]
    assert r.json()["total"] == "13.00"


def test_customer_change_cant_go_below_the_minimum(buyer, tenant, bread):
    tenant.minimum_order = Decimal("30.00")
    tenant.save()
    data = order(buyer.api, (bread, 5)).json()  # $32.50
    r = buyer.api.patch(f"{ORDERS}{data['number']}/lines/{_line(data)}", {"quantity": 2})
    assert r.status_code == 400 and r.json()["code"] == "below_minimum"
    assert OrderLine.objects.get().quantity == 5  # nothing changed


def test_paused_customers_cant_change_orders(buyer, bread):
    data = order(buyer.api, (bread, 2)).json()
    buyer.customer.ordering_paused = True
    buyer.customer.save()
    r = buyer.api.patch(f"{ORDERS}{data['number']}/lines/{_line(data)}", {"quantity": 3})
    assert r.status_code == 403


# --- The office -----------------------------------------------------------------------------------


def test_office_sees_and_filters_orders(client, buyer, tenant, bread):
    order(buyer.api, (bread, 1))
    order(buyer.api, (bread, 1), when=9)
    admin = staff_api(client, tenant)
    results = admin.get(ADMIN, **{"from": day(8)}).json()["results"]
    assert [o["number"] for o in results] == [1002]
    assert admin.get(ADMIN, search="1001").json()["results"][0]["customer_name"]
    assert admin.get(ADMIN, status="locked").json()["results"] == []
    OrderLine.objects.filter(order__number=1001).update(lock_at=sydney_now() - timedelta(hours=1))
    Order.objects.filter(number=1001).update(locks_at=sydney_now() - timedelta(hours=1))
    assert [o["number"] for o in admin.get(ADMIN, status="locked").json()["results"]] == [1001]
    assert admin.get(f"{ADMIN}/1001").json()["status"] == "locked"


def test_office_changes_after_the_cutoff_are_flagged(client, buyer, tenant, bread, cake):
    data = order(buyer.api, (bread, 2), (cake, 1)).json()
    OrderLine.objects.update(lock_at=sydney_now() - timedelta(minutes=1))
    admin = staff_api(client, tenant)
    bread_line = next(line for line in data["lines"] if line["sku"] == "SD-800")
    cake_line = next(line for line in data["lines"] if line["sku"] == "BB-1")
    r = admin.patch(f"{ADMIN}/{data['number']}/lines/{bread_line['id']}", {"quantity": 4})
    assert r.status_code == 200 and r.json()["lines"][1]["changed_after_cutoff"] is True
    r = admin.delete(f"{ADMIN}/{data['number']}/lines/{cake_line['id']}")
    assert r.json()["removed_lines"][0]["late_removal"] is True
    assert admin.delete(f"{ADMIN}/{data['number']}/lines/{bread_line['id']}").json()["code"] == (
        "cannot_cancel"
    )


def test_office_adds_a_product_and_repeats_merge(client, buyer, tenant, bread, cake):
    data = order(buyer.api, (bread, 2)).json()
    admin = staff_api(client, tenant)
    url = f"{ADMIN}/{data['number']}/lines"
    assert len(admin.post(url, {"variant": cake.pk, "quantity": 1}).json()["lines"]) == 2
    r = admin.post(url, {"variant": bread.pk, "quantity": 3})
    assert {line["sku"]: line["quantity"] for line in r.json()["lines"]} == {"SD-800": 5, "BB-1": 1}


def test_office_cancels_with_a_reason_and_the_customer_is_told(client, buyer, tenant, bread):
    number = order(buyer.api, (bread, 1)).json()["number"]
    admin = staff_api(client, tenant)
    mail.outbox.clear()
    assert admin.post(f"{ADMIN}/{number}/cancel", {"reason": ""}).status_code == 400
    r = admin.post(f"{ADMIN}/{number}/cancel", {"reason": "Customer phoned, closed that day"})
    assert r.status_code == 200 and r.json()["status"] == "cancelled"
    assert r.json()["cancelled_by"]
    assert [m.to for m in mail.outbox] == [[buyer.user.email]]
    assert "closed that day" in mail.outbox[0].body
    # A cancelled order can't be changed or cancelled again, and doesn't count for the day.
    line = OrderLine.objects.get()
    assert buyer.api.patch(f"{ORDERS}{number}/lines/{line.pk}", {"quantity": 3}).json()["code"] == (
        "order_closed"
    )
    assert (
        admin.post(f"{ADMIN}/{number}/cancel", {"reason": "again"}).json()["code"] == "order_closed"
    )


def test_office_marks_delivered_on_or_after_the_day(client, buyer, tenant, bread):
    number = order(buyer.api, (bread, 1)).json()["number"]
    admin = staff_api(client, tenant)
    r = admin.post(f"{ADMIN}/{number}/delivered")
    assert r.status_code == 400 and r.json()["code"] == "not_delivery_day_yet"
    Order.objects.update(delivery_date=sydney_today())
    r = admin.post(f"{ADMIN}/{number}/delivered")
    assert r.status_code == 200 and r.json()["status"] == "delivered"


def test_dashboard_summary(client, buyer, tenant, bread):
    order(buyer.api, (bread, 2))
    # Moved in the database so the test doesn't depend on the time of day (cutoffs).
    Order.objects.update(delivery_date=sydney_today() + timedelta(days=1))
    data = staff_api(client, tenant).get(f"{ADMIN}/summary").json()
    assert data["tomorrow"]["orders"] == 1 and data["tomorrow"]["total"] == "13.00"
    assert data["upcoming"] == 1


def test_owner_role_also_works(client, buyer, tenant, bread):
    order(buyer.api, (bread, 1))
    owner = staff_api(client, tenant, role=Role.TENANT_OWNER)
    assert owner.get(ADMIN).json()["results"][0]["number"] == 1001


# --- Order again and the order-by time -----------------------------------------------------------

USUALS = "/api/v1/orders/usuals"


def test_order_again_lists_most_ordered_with_the_last_quantity(buyer, bread, cake):
    order(buyer.api, (bread, 10), (cake, 2), when=3)
    order(buyer.api, (bread, 12), when=4)

    assert buyer.api.get(USUALS).json() == [
        {"variant": bread.pk, "options": {}, "quantity": 12, "times": 2},
        {"variant": cake.pk, "options": {}, "quantity": 2, "times": 1},
    ]


def test_order_again_skips_cancelled_orders_and_removed_lines(client, buyer, tenant, bread, cake):
    number = order(buyer.api, (bread, 5), when=3).json()["number"]
    staff_api(client, tenant).post(f"{ADMIN}/{number}/cancel", {"reason": "Closed that day"})
    data = order(buyer.api, (bread, 1), (cake, 4), when=5).json()
    line = next(x for x in data["lines"] if x["variant"] == bread.pk)
    buyer.api.delete(f"{ORDERS}{data['number']}/lines/{line['id']}")

    assert [u["variant"] for u in buyer.api.get(USUALS).json()] == [cake.pk]


def test_order_again_only_shows_your_own_orders(client, tenant, bread):
    a = Buyer(client, tenant)
    order(a.api, (bread, 3))
    b = Buyer(client, tenant)

    assert b.api.get(USUALS).json() == []


def test_order_again_needs_an_approved_customer(client, tenant, bread):
    other = staff_api(client, TenantFactory())
    assert other.get(USUALS).status_code == 403


def test_checkout_gives_each_days_order_by_time(buyer, tenant):
    from datetime import date, datetime

    tenant.default_cutoff_days_before = 1
    tenant.save()
    first = buyer.api.get(CHECKOUT).json()["delivery_dates"][0]
    order_by = datetime.fromisoformat(first["order_by"])

    assert order_by.date() == date.fromisoformat(first["date"]) - timedelta(days=1)
    assert order_by.strftime("%H:%M") == tenant.default_cutoff_time.strftime("%H:%M")
