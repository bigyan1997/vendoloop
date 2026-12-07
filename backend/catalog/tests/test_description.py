"""Formatted product descriptions: the plain copy stays in step, links are checked, and a
CSV import only replaces the formatting when the words changed."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from catalog.models import Product
from catalog.tests.factories import CategoryFactory, VariantFactory
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

COMMIT = "/api/v1/catalog/import/commit"


def doc(*nodes):
    return {"type": "doc", "content": list(nodes)}


def para(*inline):
    return {"type": "paragraph", "content": list(inline)}


def text(value, *marks):
    node = {"type": "text", "text": value}
    if marks:
        node["marks"] = list(marks)
    return node


RICH = doc(
    para(text("Naturally "), text("leavened", {"type": "bold"}), text(".")),
    {
        "type": "bulletList",
        "content": [
            {"type": "listItem", "content": [para(text("Contains: wheat"))]},
            {"type": "listItem", "content": [para(text("Keep frozen"))]},
        ],
    },
    para(text("Our story", {"type": "link", "attrs": {"href": "/pages/about-us"}})),
)


@pytest.fixture
def tenant():
    return TenantFactory()


@pytest.fixture
def product(tenant):
    return VariantFactory(
        product__category=CategoryFactory(tenant=tenant, name="Bread"),
        product__name="Rye",
        sku="RYE-1",
    ).product


def url(product):
    return f"/api/v1/catalog/products/{product.pk}"


def test_formatted_description_saves_a_plain_copy(client, tenant, product):
    r = staff_api(client, tenant).patch(url(product), {"description_rich": RICH})
    assert r.status_code == 200, r.json()
    product.refresh_from_db()
    assert product.description_rich == RICH
    assert product.description == "Naturally leavened.\nContains: wheat\nKeep frozen\nOur story"
    assert r.json()["description"] == product.description


def test_plain_description_still_works_and_becomes_paragraphs(client, tenant, product):
    r = staff_api(client, tenant).patch(url(product), {"description": " Line one \n\nLine two"})
    assert r.status_code == 200
    product.refresh_from_db()
    assert product.description == "Line one\nLine two"
    assert [n["type"] for n in product.description_rich["content"]] == ["paragraph", "paragraph"]


@pytest.mark.parametrize(
    "bad",
    [
        doc({"type": "heading", "attrs": {"level": 2}, "content": [text("No headings here")]}),
        doc({"type": "photo", "attrs": {"image": 1, "alt": "", "caption": ""}}),
        doc(para(text("x", {"type": "link", "attrs": {"href": "javascript:alert(1)"}}))),
        doc(para(text("x" * 2001))),
        "<p>html</p>",
    ],
)
def test_bad_descriptions_are_refused(client, tenant, product, bad):
    r = staff_api(client, tenant).patch(url(product), {"description_rich": bad})
    assert r.status_code == 400 and "description_rich" in r.json()
    product.refresh_from_db()
    assert product.description_rich == {"type": "doc", "content": []}


def test_customers_see_the_formatted_description(client, tenant, product):
    staff_api(client, tenant).patch(url(product), {"description_rich": RICH})
    client.logout()
    data = cafe_api(client, tenant).get("/api/v1/catalog/browse").json()
    shown = data[0]["products"][0]
    assert shown["description_rich"] == RICH


def _import(api, description):
    csv = (
        "sku,product,variant,unit,price_ex_gst,gst,category,description\n"
        f'RYE-1,Rye,Single,each,7.00,no,Bread,"{description}"\n'
    )
    file = SimpleUploadedFile("p.csv", csv.encode(), content_type="text/csv")
    return api.post(COMMIT, {"file": file}, format="multipart")


def test_import_keeps_formatting_when_the_words_are_the_same(client, tenant, product):
    api = staff_api(client, tenant)
    api.patch(url(product), {"description_rich": RICH})
    plain = Product.objects.get(pk=product.pk).description
    assert _import(api, plain).status_code == 200
    assert Product.objects.get(pk=product.pk).description_rich == RICH


def test_import_replaces_the_description_when_the_words_change(client, tenant, product):
    api = staff_api(client, tenant)
    api.patch(url(product), {"description_rich": RICH})
    assert _import(api, "Dark rye\nBaked Fridays").status_code == 200
    product.refresh_from_db()
    assert product.description == "Dark rye\nBaked Fridays"
    assert product.description_rich == doc(para(text("Dark rye")), para(text("Baked Fridays")))
