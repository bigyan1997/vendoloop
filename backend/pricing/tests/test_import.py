"""Price list CSV import: preview, then all-or-nothing commit."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from catalog.tests.factories import VariantFactory
from catalog.tests.helpers import staff_api
from pricing.models import PriceListItem
from pricing.tests.factories import PriceListFactory, PriceListItemFactory
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def tenant():
    return TenantFactory()


@pytest.fixture
def api(client, tenant):
    return staff_api(client, tenant)


@pytest.fixture
def price_list(tenant):
    return PriceListFactory(tenant=tenant)


@pytest.fixture
def bread(tenant):
    return VariantFactory(product__category__tenant=tenant, sku="BRD-SD-800")


@pytest.fixture
def milk(tenant):
    return VariantFactory(product__category__tenant=tenant, sku="MLK-2L")


def upload(api, price_list, step, text):
    file = SimpleUploadedFile("prices.csv", text.encode(), content_type="text/csv")
    url = f"/api/v1/pricing/price-lists/{price_list.id}/import/{step}"
    return api.post(url, {"file": file}, format="multipart")


def breaks(price_list, variant):
    return [
        (i.min_qty, i.price)
        for i in PriceListItem.objects.filter(price_list=price_list, variant=variant)
    ]


def test_preview_saves_nothing_then_commit_saves(api, price_list, bread, milk):
    text = "sku,price_ex_gst,min_qty\nbrd-sd-800,$4.50,\nBRD-SD-800,4.10,10\nMLK-2L,3.20,1\n"
    preview = upload(api, price_list, "preview", text).json()
    assert preview["can_import"] is True
    assert preview["variants_added"] == 2
    assert not PriceListItem.objects.exists()

    result = upload(api, price_list, "commit", text).json()
    assert result["variants_added"] == 2
    assert breaks(price_list, bread) == [(1, D("4.50")), (10, D("4.10"))]
    assert breaks(price_list, milk) == [(1, D("3.20"))]


def test_update_remove_and_leave_alone(api, tenant, price_list, bread, milk):
    untouched = VariantFactory(product__category__tenant=tenant, sku="EGG-12")
    for variant in (bread, milk, untouched):
        PriceListItemFactory(price_list=price_list, variant=variant, price=D("9.00"))
    text = "sku,price_ex_gst\nBRD-SD-800,4.00\nMLK-2L,\n"
    result = upload(api, price_list, "commit", text).json()
    assert (result["variants_updated"], result["variants_removed"]) == (1, 1)
    assert breaks(price_list, bread) == [(1, D("4.00"))]
    assert breaks(price_list, milk) == []
    assert breaks(price_list, untouched) == [(1, D("9.00"))]


def test_any_error_means_nothing_is_saved(api, price_list, bread):
    text = (
        "sku,price_ex_gst,min_qty\n"
        "BRD-SD-800,4.00,1\n"
        "NOPE,1.00,1\n"
        "BRD-SD-800,abc,5\n"
        "BRD-SD-800,3.00,0\n"
    )
    response = upload(api, price_list, "commit", text)
    assert response.status_code == 400
    messages = {(e["row"], e["column"]) for e in response.json()["errors"]}
    assert messages == {(3, "sku"), (4, "price_ex_gst"), (5, "min_qty")}
    assert not PriceListItem.objects.exists()


def test_duplicate_breaks_and_blank_price_with_others_are_errors(api, price_list, bread, milk):
    text = "sku,price_ex_gst,min_qty\nBRD-SD-800,4,1\nBRD-SD-800,3,1\nMLK-2L,,\nMLK-2L,2,5\n"
    result = upload(api, price_list, "preview", text).json()
    assert result["can_import"] is False
    assert result["error_count"] == 2


def test_archived_variant_and_other_wholesalers_sku_are_refused(api, tenant, price_list):
    VariantFactory(product__category__tenant=tenant, sku="OLD-1", archived_at=timezone.now())
    VariantFactory(product__category__tenant=TenantFactory(), sku="THEIRS-1")
    text = "sku,price_ex_gst\nOLD-1,1\nTHEIRS-1,1\n"
    errors = upload(api, price_list, "preview", text).json()["errors"]
    assert [e["message"] for e in errors] == [
        "This variant is archived.",
        "No product has this SKU.",
    ]


def test_formula_cells_are_refused(api, price_list):
    result = upload(api, price_list, "preview", "sku,price_ex_gst\n=HYPERLINK(1),1\n").json()
    assert result["errors"][0]["message"].startswith("Can't start with")


def test_archived_list_refuses_imports(api, tenant):
    archived = PriceListFactory(tenant=tenant, archived_at=timezone.now())
    response = upload(api, archived, "preview", "sku,price_ex_gst\nX,1\n")
    assert response.json()["code"] == "price_list_archived"


def test_wrong_columns(api, price_list):
    response = upload(api, price_list, "preview", "sku,price\nX,1\n")
    assert response.json()["code"] == "import_file_error"


def test_template(api):
    response = api.get("/api/v1/pricing/import/template", type="csv")
    assert response.content.decode().splitlines()[0] == "sku,price_ex_gst,min_qty"
    assert api.get("/api/v1/pricing/import/template")["Content-Disposition"].endswith('.xlsx"')
