"""The regular-orders API: customers manage their own, the office manages anyone's, and no one
sees another customer's or another wholesaler's."""

from datetime import time, timedelta
from decimal import Decimal

import pytest

from catalog.tests.factories import CategoryFactory, VariantFactory
from catalog.tests.helpers import staff_api
from common.time import sydney_today
from orders.tests.test_orders import Buyer
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/standing/"
WEEKDAY = (sydney_today() + timedelta(days=3)).weekday()


@pytest.fixture
def tenant():
    return TenantFactory(
        delivery_weekdays=[0, 1, 2, 3, 4, 5, 6],
        default_cutoff_days_before=0,
        default_cutoff_time=time(23, 59),
    )


@pytest.fixture
def bread(tenant):
    return VariantFactory(
        product__category=CategoryFactory(tenant=tenant),
        product__name="Sourdough",
        base_price=Decimal("6.00"),
    )


@pytest.fixture
def buyer(client, tenant):
    return Buyer(client, tenant)


def body(variant, qty, **extra):
    return {"weekday": WEEKDAY, "lines": [{"variant": variant.pk, "quantity": qty}], **extra}


def test_customer_sets_up_changes_pauses_and_resumes(buyer, bread):
    created = buyer.api.post(URL, body(bread, 12, reference="PO-9"))
    assert created.status_code == 201, created.json()
    data = created.json()
    assert data["weekday_name"] and data["active"] is True
    assert data["lines"][0] == {
        "variant": bread.pk, "quantity": 12, "product_name": "Sourdough",
        "variant_name": bread.name, "sku": bread.sku, "available": True, "options": {},
    }  # fmt: skip
    assert len(data["upcoming"]) == 2

    listed = buyer.api.get(URL).json()
    assert [s["id"] for s in listed["standing_orders"]] == [data["id"]]
    assert listed["delivery_weekdays"] == [0, 1, 2, 3, 4, 5, 6]

    changed = buyer.api.client.put(
        f"{URL}{data['id']}",
        {"lines": [{"variant": bread.pk, "quantity": 5}]},
        content_type="application/json",
        HTTP_HOST=_host(buyer),
        **buyer.api.headers,
    ).json()
    assert changed["lines"][0]["quantity"] == 5

    paused = buyer.api.post(f"{URL}{data['id']}/pause", {}).json()
    assert paused["active"] is False and paused["upcoming"] == []
    resumed = buyer.api.post(f"{URL}{data['id']}/resume", {}).json()
    assert resumed["active"] is True and len(resumed["upcoming"]) == 2


def _host(buyer):
    from accounts.tests.helpers import host

    return host(buyer.api.tenant)


def test_customer_skips_one_week(buyer, bread):
    data = buyer.api.post(URL, body(bread, 2)).json()
    number = data["upcoming"][0]["number"]
    order = buyer.api.get(f"/api/v1/orders/{number}").json()
    assert order["standing_order"] == data["id"] and order["skip_until"]

    skipped = buyer.api.post(f"{URL}orders/{number}/skip", {})
    assert skipped.status_code == 200
    assert skipped.json()["status"] == "cancelled"
    assert len(buyer.api.get(URL).json()["standing_orders"][0]["upcoming"]) == 1


def test_mistakes_get_clear_answers(buyer, bread):
    assert buyer.api.post(URL, {"lines": []}).status_code == 400
    buyer.api.post(URL, body(bread, 1))
    assert buyer.api.post(URL, body(bread, 1)).json()["code"] == "standing_day_taken"


def test_customers_only_see_their_own(client, tenant, bread):
    a = Buyer(client, tenant)
    data = a.api.post(URL, body(bread, 1)).json()
    b = Buyer(client, tenant)
    assert b.api.get(URL).json()["standing_orders"] == []
    assert b.api.post(f"{URL}{data['id']}/pause", {}).status_code == 404
    number = data["upcoming"][0]["number"]
    assert b.api.post(f"{URL}orders/{number}/skip", {}).status_code == 404


def test_office_manages_a_customers_regular_orders(client, tenant, buyer, bread):
    office = staff_api(client, tenant)
    url = f"{URL}admin/customers/{buyer.customer.pk}"
    created = office.post(url, body(bread, 3))
    assert created.status_code == 201
    assert office.get(url).json()["standing_orders"][0]["lines"][0]["quantity"] == 3
    paused = office.post(f"{url}/{created.json()['id']}/pause", {})
    assert paused.json()["active"] is False


def test_customers_cant_use_the_office_side(buyer):
    assert buyer.api.get(f"{URL}admin/customers/{buyer.customer.pk}").status_code == 403


def test_another_wholesaler_never_sees_them(client, buyer, bread):
    data = buyer.api.post(URL, body(bread, 1)).json()
    other = staff_api(client, TenantFactory())
    assert other.get(f"{URL}admin/customers/{buyer.customer.pk}").status_code == 404
    number = data["upcoming"][0]["number"]
    assert other.post(f"{URL}admin/orders/{number}/skip", {}).status_code == 404
