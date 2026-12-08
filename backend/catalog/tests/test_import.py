"""CSV import: preview, then all-or-nothing commit."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from accounts.models import AuditEvent
from catalog.models import Category, Product, Variant
from catalog.tests.factories import CategoryFactory, ProductFactory, SupplierFactory, VariantFactory
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

PREVIEW = "/api/v1/catalog/import/preview"
COMMIT = "/api/v1/catalog/import/commit"
HEADER = "sku,product,variant,unit,price_ex_gst,gst,category,pack_size,supplier"
GOOD = (
    f"{HEADER}\n"
    "BRD-SD-800,Sourdough loaf,800g single,each,6.50,no,Bread,1,Sonoma Bakery\n"
    "BRD-SD-C6,Sourdough loaf,Case of 6,case,$36.00,no,Bread,6,Sonoma Bakery\n"
    "DRK-CB-1L,Cold brew,1 litre,l,12.00,yes,Drinks,,\n"
)


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 10, "products": 5}))


@pytest.fixture
def api(client, tenant):
    return staff_api(client, tenant)


def upload(api, url, text, name="products.csv", encoding="utf-8"):
    file = SimpleUploadedFile(name, text.encode(encoding), content_type="text/csv")
    return api.post(url, {"file": file}, format="multipart")


def test_preview_says_what_would_happen_and_saves_nothing(api):
    data = upload(api, PREVIEW, GOOD).json()
    assert data["can_import"] is True
    assert data["products_created"] == 2
    assert data["variants_created"] == 3
    assert data["categories_created"] == ["Bread", "Drinks"]
    assert data["suppliers_created"] == ["Sonoma Bakery"]
    assert Product.objects.count() == 0


def test_commit_creates_everything(api, tenant):
    response = upload(api, COMMIT, GOOD)
    assert response.status_code == 200, response.json()
    sourdough = Product.objects.get(tenant=tenant, name="Sourdough loaf")
    assert sourdough.category.name == "Bread"
    assert sourdough.supplier.name == "Sonoma Bakery"
    case = Variant.objects.get(sku="BRD-SD-C6")
    assert (case.base_price, case.pack_size, case.unit) == (Decimal("36.00"), 6, "case")
    assert Variant.objects.get(sku="DRK-CB-1L").gst_applicable is True
    assert Product.objects.get(name="Cold brew").supplier is None
    event = AuditEvent.objects.get(action="catalog.import")
    assert event.data["variants_created"] == 3


def test_existing_sku_is_updated_and_unchanged_rows_are_counted(api, tenant):
    upload(api, COMMIT, GOOD)
    changed = GOOD.replace("Case of 6,case,$36.00", "Case of 6,case,38.00")
    data = upload(api, COMMIT, changed).json()
    assert data["variants_updated"] == 1
    assert data["variants_unchanged"] == 2
    assert data["products_created"] == 0
    assert Variant.objects.get(sku="BRD-SD-C6").base_price == Decimal("38.00")
    assert Product.objects.filter(tenant=tenant).count() == 2


def test_new_sku_joins_an_existing_product_with_the_same_name(api, tenant):
    product = ProductFactory(
        category=CategoryFactory(tenant=tenant, name="Bread"), name="Sourdough loaf"
    )
    upload(api, COMMIT, f"{HEADER}\nNEW-1,sourdough loaf,Half,each,3.50,no,Bread,,\n")
    assert Variant.objects.get(sku="NEW-1").product == product


def test_left_out_columns_are_not_touched(api, tenant):
    supplier = SupplierFactory(tenant=tenant, name="Sonoma")
    variant = VariantFactory(
        product__category__tenant=tenant, product__supplier=supplier, sku="A-1", product__name="Rye"
    )
    csv = (
        "sku,product,variant,unit,price_ex_gst,gst,category\n"
        f"A-1,Rye,Single,each,7.00,no,{variant.product.category.name}\n"
    )
    upload(api, COMMIT, csv)
    variant.refresh_from_db()
    assert variant.base_price == Decimal("7.00")
    assert variant.product.supplier == supplier


def test_one_bad_row_means_nothing_is_saved(api):
    bad = GOOD + "BAD-1,Thing,x,each,abc,no,Bread,,\n"
    response = upload(api, COMMIT, bad)
    assert response.status_code == 400
    assert response.json()["errors"] == [
        {"row": 5, "column": "price_ex_gst", "message": "Enter a price like 6.50 (ex GST)."}
    ]
    assert Product.objects.count() == 0
    assert Category.objects.count() == 0


@pytest.mark.parametrize(
    ("row", "column"),
    [
        ('X-1,=HYPERLINK("http://evil"),a,each,1.00,no,Bread,,', "product"),
        ("X-1,Thing,@SUM(A1),each,1.00,no,Bread,,", "variant"),
        ("X-1,Thing,a,each,1.00,maybe,Bread,,", "gst"),
        ("X-1,Thing,a,bucket,1.00,no,Bread,,", "unit"),
        ("X-1,Thing,a,each,1.234,no,Bread,,", "price_ex_gst"),
        ("X-1,Thing,a,each,-1,no,Bread,,", "price_ex_gst"),
        ("X 1,Thing,a,each,1.00,no,Bread,,", "sku"),
        ("X-1,Thing,a,each,1.00,no,,,", "category"),
        ("X-1,Thing,a,each,1.00,no,Bread,0,", "pack_size"),
    ],
)
def test_row_errors_name_the_row_and_column(api, row, column):
    data = upload(api, PREVIEW, f"{HEADER}\n{row}\n").json()
    assert data["can_import"] is False
    assert data["errors"][0]["row"] == 2
    assert data["errors"][0]["column"] == column


def test_duplicate_sku_in_the_file(api):
    data = upload(api, PREVIEW, GOOD + "brd-sd-800,Other,x,each,1.00,no,Bread,,\n").json()
    assert data["errors"] == [{"row": 5, "column": "sku", "message": "Same SKU as row 2."}]


def test_rows_for_one_product_must_agree(api):
    data = upload(
        api,
        PREVIEW,
        GOOD.replace("Case of 6,case,$36.00,no,Bread", "Case of 6,case,$36.00,no,Cakes"),
    ).json()
    assert data["errors"][0]["column"] == "category"


def test_archived_sku_must_be_restored_first(api, tenant):
    from django.utils import timezone

    VariantFactory(product__category__tenant=tenant, sku="BRD-SD-800", archived_at=timezone.now())
    data = upload(api, PREVIEW, GOOD).json()
    assert "archived" in data["errors"][0]["message"]


def test_plan_limit_blocks_the_whole_import(api, tenant):
    ProductFactory.create_batch(4, category__tenant=tenant)
    data = upload(api, PREVIEW, GOOD).json()
    assert data["can_import"] is False
    assert "Your plan allows 5" in data["limit_message"]
    assert upload(api, COMMIT, GOOD).status_code == 400
    assert Product.objects.filter(tenant=tenant).count() == 4


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("products.xlsx", GOOD, "doesn't look like an Excel"),
        ("products.xls", GOOD, "old Excel file (.xls)"),
        ("products.txt", GOOD, "Upload an Excel (.xlsx) or CSV file"),
        ("products.csv", "sku,product\nA,B\n", "Missing column(s)"),
        ("products.csv", GOOD.replace("supplier", "secret"), "Unknown column(s): secret"),
        ("products.csv", HEADER + "\n", "no products"),
        ("products.csv", "a\x00b", "doesn't look like a CSV"),
        ("products.csv", f"{HEADER}\nA,B,c,each,1,no,Bread,1,S,extra\n", "more cells"),
    ],
)
def test_unreadable_files_are_refused(api, name, text, message):
    response = upload(api, PREVIEW, text, name=name)
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_excel_windows_encoding_and_bom_are_read(api):
    text = GOOD.replace("Sonoma Bakery", "Café Sonoma")
    assert upload(api, PREVIEW, text, encoding="cp1252").json()["can_import"] is True
    assert upload(api, PREVIEW, "﻿" + text, encoding="utf-8").json()["can_import"] is True


def test_another_wholesalers_skus_and_names_dont_count(api, tenant):
    VariantFactory(sku="BRD-SD-800", product__name="Sourdough loaf")  # someone else's
    CategoryFactory(name="Bread")
    data = upload(api, COMMIT, GOOD).json()
    assert data["variants_created"] == 3
    assert data["categories_created"] == ["Bread", "Drinks"]
    assert Variant.objects.filter(sku="BRD-SD-800").count() == 2


def test_cafes_cant_import(client, tenant):
    response = upload(cafe_api(client, tenant), PREVIEW, GOOD)
    assert response.status_code == 403


def test_template_downloads_as_excel_or_csv(api):
    from io import BytesIO

    from openpyxl import load_workbook

    excel = api.get("/api/v1/catalog/import/template")
    assert excel["Content-Disposition"].endswith('.xlsx"')
    rows = list(load_workbook(BytesIO(excel.content)).active.iter_rows(values_only=True))
    assert rows[0][:6] == ("sku", "product", "variant", "unit", "price_ex_gst", "gst")

    response = api.get("/api/v1/catalog/import/template", type="csv")
    assert response["Content-Type"].startswith("text/csv")
    assert response.content.decode().startswith("sku,product,variant,unit,price_ex_gst,gst")


def test_an_excel_file_imports_like_the_csv(api, tenant):
    from common.tests.test_spreadsheets import xlsx

    rows = [line.split(",") for line in GOOD.strip().splitlines()]
    rows[1][4] = 6.5  # numbers typed as numbers in Excel
    rows[1][7] = 1
    file = SimpleUploadedFile("products.xlsx", xlsx(rows))
    data = api.post(COMMIT, {"file": file}, format="multipart").json()

    assert data["can_import"] is True
    assert Variant.objects.get(tenant=tenant, sku="BRD-SD-800").base_price == Decimal("6.50")
