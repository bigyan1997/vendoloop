"""Product options ("Cut: Uncut / Thin 14mm"): set on the product by the office, chosen by the
customer when ordering, copied onto the order line, and kept apart per choice."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError

from accounts.models import Role
from catalog import options
from catalog.tests.helpers import staff_api
from common.time import sydney_today
from orders.models import OrderLine
from orders.tests.test_orders import ADMIN, ORDERS, QUOTE, day
from standing.models import StandingOrderLine
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

CUT = [{"name": "Cut", "choices": ["Uncut", "Thin 14mm", "Thick 20mm"]}]
STANDING = "/api/v1/standing/"


@pytest.fixture
def sliced(bread):
    bread.product.options = CUT
    bread.product.save()
    return bread


def line(v, qty, **chosen):
    return {"variant": v.pk, "quantity": qty, "options": chosen}


def place(api, *lines):
    return api.post(ORDERS, {"delivery_date": day(7), "lines": list(lines)})


# --- The product's options --------------------------------------------------------------------


def test_options_are_tidied_and_checked():
    assert options.clean_definition([{"name": " Cut ", "choices": ["Uncut", "Thin  14mm"]}]) == [
        {"name": "Cut", "choices": ["Uncut", "Thin 14mm"]}
    ]
    for bad in (
        [{"name": "Cut", "choices": ["Only one"]}],
        [{"name": "Cut", "choices": ["A", "a"]}],
        [{"name": "Cut", "choices": ["A", "B"]}, {"name": "cut", "choices": ["A", "B"]}],
        [{"name": "", "choices": ["A", "B"]}],
        [{"name": "Cut", "choices": ["A", 3]}],
        [{"name": "Cut", "choices": ["A", "B"], "price": "2.00"}],
        [{"name": f"O{i}", "choices": ["A", "B"]} for i in range(options.MAX_OPTIONS + 1)],
        "Cut",
    ):
        with pytest.raises(ValidationError):
            options.clean_definition(bad)


def test_the_office_sets_a_products_options(client, tenant, bread):
    api = staff_api(client, tenant, role=Role.TENANT_OWNER)
    url = f"/api/v1/catalog/products/{bread.product_id}"
    r = api.patch(url, {"options": [{"name": "Cut", "choices": ["Uncut", "Thin"]}]})
    assert r.status_code == 200, r.json()
    assert r.json()["options"] == [{"name": "Cut", "choices": ["Uncut", "Thin"]}]
    assert api.patch(url, {"options": [{"name": "Cut", "choices": ["x"]}]}).status_code == 400


# --- Ordering ---------------------------------------------------------------------------------


def test_the_choice_is_required_and_copied_onto_the_line(buyer, sliced):
    missing = place(buyer.api, line(sliced, 2))
    assert missing.status_code == 400 and missing.json()["code"] == "bad_options"
    unknown = place(buyer.api, line(sliced, 2, Cut="Diagonal"))
    assert unknown.json()["code"] == "bad_options"
    extra = place(buyer.api, line(sliced, 2, Cut="Uncut", Colour="Red"))
    assert extra.json()["code"] == "bad_options"

    placed = place(buyer.api, line(sliced, 2, cut="thin 14MM"))  # case doesn't matter
    assert placed.status_code == 201, placed.json()
    saved = OrderLine.objects.get(order__number=placed.json()["number"])
    assert saved.options == {"Cut": "Thin 14mm"}  # the product's own spelling
    assert placed.json()["lines"][0]["options"] == {"Cut": "Thin 14mm"}


def test_different_choices_are_separate_lines_same_choices_merge(buyer, sliced):
    placed = place(
        buyer.api,
        line(sliced, 2, Cut="Uncut"),
        line(sliced, 3, Cut="Thin 14mm"),
        line(sliced, 1, Cut="thin 14mm"),
    )
    assert placed.status_code == 201, placed.json()
    lines = {tuple(x["options"].values()): x["quantity"] for x in placed.json()["lines"]}
    assert lines == {("Uncut",): 2, ("Thin 14mm",): 4}


def test_products_without_options_take_none(buyer, bread):
    assert place(buyer.api, line(bread, 1)).status_code == 201
    assert place(buyer.api, line(bread, 1, Cut="Thin")).json()["code"] == "bad_options"


def test_quote_flags_missing_choices_without_saving(buyer, sliced):
    q = buyer.api.post(QUOTE, {"delivery_date": day(7), "lines": [line(sliced, 1)]}).json()
    assert q["problems"] == ["options"] and q["ok"] is False
    assert q["lines"][0]["problem"] == "options"
    assert OrderLine.objects.count() == 0


def test_options_must_be_short_text(buyer, sliced):
    r = buyer.api.post(
        ORDERS,
        {"delivery_date": day(7), "lines": [{"variant": sliced.pk, "quantity": 1, "options": []}]},
    )
    assert r.status_code == 400
    long = place(buyer.api, line(sliced, 1, Cut="x" * 500))
    assert long.status_code == 400


def test_the_office_adds_with_a_choice_and_it_adds_up_only_for_the_same_choice(
    client, tenant, buyer, sliced
):
    number = place(buyer.api, line(sliced, 2, Cut="Uncut")).json()["number"]
    office = staff_api(client, tenant)
    url = f"{ADMIN}/{number}/lines"
    assert office.post(url, line(sliced, 1)).json()["code"] == "bad_options"
    office.post(url, line(sliced, 1, Cut="Uncut"))
    data = office.post(url, line(sliced, 5, Cut="Thick 20mm")).json()
    lines = {x["options"]["Cut"]: x["quantity"] for x in data["lines"]}
    assert lines == {"Uncut": 3, "Thick 20mm": 5}


# --- Regular orders ---------------------------------------------------------------------------


def test_regular_orders_keep_the_choice(buyer, tenant, sliced):
    weekday = (sydney_today() + timedelta(days=3)).weekday()
    r = buyer.api.post(STANDING, {"weekday": weekday, "lines": [line(sliced, 4, Cut="thin 14mm")]})
    assert r.status_code == 201, r.json()
    assert r.json()["lines"][0]["options"] == {"Cut": "Thin 14mm"}
    made = OrderLine.objects.filter(order__standing_order_id=r.json()["id"])
    assert made.count() == 2
    assert all(x.options == {"Cut": "Thin 14mm"} for x in made)

    bad = buyer.api.post(STANDING, {"weekday": (weekday + 1) % 7, "lines": [line(sliced, 1)]})
    assert bad.json()["code"] == "bad_options"


def test_regular_order_lines_with_choices_that_no_longer_exist_are_left_out(buyer, tenant, sliced):
    from django.core import mail

    from orders.models import Order
    from standing import services

    weekday = (sydney_today() + timedelta(days=3)).weekday()
    r = buyer.api.post(STANDING, {"weekday": weekday, "lines": [line(sliced, 4, Cut="Uncut")]})
    so_id = r.json()["id"]
    Order.objects.filter(standing_order_id=so_id).update(status="cancelled")
    sliced.product.options = [{"name": "Cut", "choices": ["Thin", "Thick"]}]  # Uncut gone
    sliced.product.save()
    mail.outbox.clear()

    from standing.models import StandingOrder

    assert services.generate_for(StandingOrder.objects.get(pk=so_id)) == 0
    assert len(mail.outbox) == 2  # the customer is told, once per day it affected
    assert StandingOrderLine.objects.get().options == {"Cut": "Uncut"}  # template untouched


def test_another_wholesaler_cant_see_the_options(client, sliced):
    other = staff_api(client, TenantFactory())
    assert other.get(f"/api/v1/catalog/products/{sliced.product_id}").status_code == 404


def test_the_choice_is_in_the_order_emails(buyer, sliced):
    from django.core import mail

    place(buyer.api, line(sliced, 2, Cut="Thin 14mm"))
    assert all("Sourdough, 800g, Thin 14mm (SD-800)" in m.body for m in mail.outbox)
