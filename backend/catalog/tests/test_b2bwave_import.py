"""Importing a B2B Wave product export as it comes out of B2B Wave (catalog/b2bwave.py)."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import AuditEvent
from catalog.models import Category, Product, Variant
from catalog.tests.helpers import cafe_api, staff_api
from common.tests.test_spreadsheets import xlsx
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

PREVIEW = "/api/v1/catalog/import/preview"
COMMIT = "/api/v1/catalog/import/commit"
# The columns B2B Wave exports (shortened: the real file has ~44).
HEADER = [
    "product_sku", "category_path", "extra_categories", "product_name", "product_desc",
    "Wholesale Price list", "ACS19072019", "product_tax", "product_unit", "product_active",
    "is_private", "available_options", "option_values_Select Loaf Cut Size",
    "option_values_Select Friand Box Size",
]  # fmt: skip


def row(sku, name, price="10.0", **extra):
    cells = {
        "product_sku": sku,
        "category_path": "Breads/Loaves",
        "product_name": name,
        "product_desc": "",
        "Wholesale Price list": price,
        "ACS19072019": "99.0",
        "product_tax": "Taxable",
        "product_active": "1",
        "is_private": "0",
        **extra,
    }
    return [cells.get(h, "") for h in HEADER]


ROWS = [
    row(
        "SD1", "Rye Sourdough - 620g Loaf - Each", "7.5",
        product_tax="Non Taxable",
        extra_categories="Dietary Requirements/Vegan;Best Sellers",
        product_desc="<p>Dark &amp; <b>dense</b>.</p><ul><li>Rye</li><li>Salt</li></ul>",
        available_options="Select Loaf Cut Size",
        **{"option_values_Select Loaf Cut Size": "Uncut,Thin -14mm,Thick-20mm"},
    ),
    row(
        "FR1", "Orange Friands, Box of 12 or 20.", "21",
        category_path="Single Serve - Desserts/Friands",
        available_options="Select Friand Box Size",
        **{"option_values_Select Friand Box Size": "all"},
    ),
    row("CK6", "Flower Brownie - Box of 6", "39.3", category_path="MOTHER'S DAY"),
    row("OLD", "Old Cake", product_active="0"),
    row("SD1", "Rye Sourdough copy", product_active="1"),  # same SKU again
    row("PRV", "Hotel Loaf - Crate of 11", is_private="1"),
    row("CU2", "Strawberry - Large Cupcake - Box of 6"),
    row("CU3", "Strawberry - large Cupcake - Box of 6"),  # same name, other case
]  # fmt: skip


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 10, "products": 20}))


@pytest.fixture
def api(client, tenant):
    return staff_api(client, tenant)


def send(api, url, rows=ROWS, *, header=HEADER, **data):
    file = SimpleUploadedFile("export.xlsx", xlsx([header, *rows]))
    return api.post(url, {"file": file, "source": "b2bwave", **data}, format="multipart")


def test_preview_explains_what_was_left_out_and_saves_nothing(api):
    data = send(api, PREVIEW).json()
    assert data["can_import"] is True, data["errors"]
    assert data["products_created"] == 6
    notes = data["notes"]
    assert notes["skipped_inactive"] == 1
    assert notes["duplicate_skus"] == [{"row": 6, "sku": "SD1", "name": "Rye Sourdough copy"}]
    assert notes["options_to_add"] == [
        {"product": "Orange Friands, Box of 12 or 20.", "option": "Friand Box Size"}
    ]
    assert notes["hidden_private"] == ["Hotel Loaf - Crate of 11"]
    assert notes["renamed"][0]["to"] == "Strawberry - large Cupcake - Box of 6 (CU3)"
    assert Product.objects.count() == 0


def test_commit_maps_b2b_wave_columns_to_ours(api, tenant):
    assert send(api, COMMIT).json()["imported"] is True

    rye = Variant.objects.get(sku="SD1")
    assert rye.product.name == "Rye Sourdough - 620g Loaf - Each"
    assert (rye.name, rye.unit, rye.pack_size) == ("Each", "each", Decimal("1"))
    assert rye.base_price == Decimal("7.50")  # the first price column; the other is ignored
    assert rye.gst_applicable is False
    assert rye.product.category.path == "Breads / Loaves"  # the same tree as B2B Wave
    assert sorted(c.path for c in rye.product.extra_categories.all()) == [
        "Best Sellers", "Dietary Requirements / Vegan",
    ]  # fmt: skip
    assert rye.product.options == [
        {"name": "Loaf Cut Size", "choices": ["Uncut", "Thin -14mm", "Thick-20mm"]}
    ]
    assert rye.product.description == "Dark & dense.\nRye\nSalt"

    box = Variant.objects.get(sku="CK6")
    assert (box.name, box.unit, box.pack_size, box.gst_applicable) == (
        "Box of 6", "box", Decimal("6"), True,
    )  # fmt: skip
    assert Variant.objects.get(sku="PRV").is_active is False  # private: hidden
    assert Variant.objects.get(sku="FR1").product.options == []
    assert not Variant.objects.filter(sku="OLD").exists()
    assert Category.objects.filter(tenant=tenant, name="MOTHER'S DAY").exists()
    event = AuditEvent.objects.get(action="catalog.import")
    assert event.data["source"] == "b2bwave"


def test_switched_off_products_can_come_in_hidden(api):
    send(api, COMMIT, include_inactive="yes")
    assert Variant.objects.get(sku="OLD").is_active is False


def test_importing_the_same_export_again_changes_nothing(api):
    send(api, COMMIT)
    data = send(api, PREVIEW).json()
    assert data["products_created"] == 0 and data["variants_updated"] == 0
    assert data["variants_unchanged"] == 6


def test_a_file_that_isnt_a_b2b_wave_export_is_refused(api):
    data = send(api, PREVIEW, [["A1", "Bread"]], header=["sku", "product"]).json()
    assert data["code"] == "import_file_error"
    assert "B2B Wave" in data["detail"]


def test_bad_rows_still_block_everything(api):
    bad = [row("TEST 2", "Bad sku"), row("OK1", "Fine", price="abc")]
    data = send(api, COMMIT, bad).json()
    assert data["code"] == "import_has_errors"
    assert {e["column"] for e in data["errors"]} == {"sku", "price_ex_gst"}
    assert Product.objects.count() == 0


def test_formulas_in_the_export_are_refused(api):
    data = send(api, PREVIEW, [row("X1", "=HYPERLINK(1)")]).json()
    assert data["can_import"] is False


def test_plan_limit_applies(client):
    tenant = TenantFactory(plan=PlanFactory(limits={"customers": 10, "products": 2}))
    data = send(staff_api(client, tenant), PREVIEW).json()
    assert data["can_import"] is False and "Your plan allows 2" in data["limit_message"]


def test_unknown_source_and_customers_are_refused(client, api, tenant):
    file = SimpleUploadedFile("export.xlsx", xlsx([HEADER, *ROWS]))
    r = api.post(PREVIEW, {"file": file, "source": "shopify"}, format="multipart")
    assert r.status_code == 400
    assert send(cafe_api(client, tenant), PREVIEW).status_code == 403


def test_only_the_importing_wholesaler_gets_the_products(client, api):
    other = TenantFactory()
    send(api, COMMIT)
    assert not Product.objects.filter(tenant=other).exists()
