"""Categories in a tree (Breads > Loaves > Sourdough) and extra categories (agreed 08/12/2026)."""

from datetime import time

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from catalog.models import Category, Product
from catalog.selectors import cutoff_rule
from catalog.tests.factories import CategoryFactory, ProductFactory, VariantFactory
from catalog.tests.helpers import cafe_api, staff_api
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

CATEGORIES = "/api/v1/catalog/categories"
BROWSE = "/api/v1/catalog/browse"
COMMIT = "/api/v1/catalog/import/commit"
PREVIEW = "/api/v1/catalog/import/preview"


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"customers": 10, "products": None}))


@pytest.fixture
def api(client, tenant):
    return staff_api(client, tenant)


def tree(tenant, *names):
    """tree(t, "Breads", "Loaves") -> the Loaves category under Breads."""
    parent = None
    for name in names:
        parent, _ = Category.objects.get_or_create(tenant=tenant, name=name, parent=parent)
    return parent


# --- Admin: building the tree ---------------------------------------------------------------


def test_three_levels_and_no_more(api, tenant):
    breads = api.post(CATEGORIES, {"name": "Breads"}).json()
    loaves = api.post(CATEGORIES, {"name": "Loaves", "parent": breads["id"]}).json()
    sourdough = api.post(CATEGORIES, {"name": "Sourdough", "parent": loaves["id"]}).json()
    assert sourdough["path"] == "Breads / Loaves / Sourdough"

    r = api.post(CATEGORIES, {"name": "Rye", "parent": sourdough["id"]})
    assert r.status_code == 400 and r.json()["code"] == "bad_category_parent"
    # Moving Breads (3 levels tall) under another category would make 4.
    other = api.post(CATEGORIES, {"name": "Other"}).json()
    r = api.patch(f"{CATEGORIES}/{breads['id']}", {"parent": other["id"]})
    assert r.status_code == 400


def test_a_category_cant_go_inside_itself(api, tenant):
    breads = tree(tenant, "Breads")
    loaves = tree(tenant, "Breads", "Loaves")
    for parent in (breads, loaves):
        r = api.patch(f"{CATEGORIES}/{breads.pk}", {"parent": parent.pk})
        assert r.status_code == 400


def test_names_are_unique_among_siblings_only(api, tenant):
    single = tree(tenant, "Single serve")
    large = tree(tenant, "Large")
    assert api.post(CATEGORIES, {"name": "Quiches", "parent": single.pk}).status_code == 201
    assert api.post(CATEGORIES, {"name": "Quiches", "parent": large.pk}).status_code == 201
    r = api.post(CATEGORIES, {"name": "quiches", "parent": large.pk})
    assert r.status_code == 400 and r.json()["code"] == "duplicate_name"
    assert api.post(CATEGORIES, {"name": "Quiches"}).status_code == 201  # top level


def test_names_cant_contain_import_separators(api):
    assert api.post(CATEGORIES, {"name": "Cakes/Slices"}).status_code == 400


def test_another_wholesalers_category_cant_be_a_parent(api):
    theirs = CategoryFactory(tenant=TenantFactory())
    assert api.post(CATEGORIES, {"name": "Mine", "parent": theirs.pk}).status_code == 400


def test_only_empty_categories_can_be_deleted(api, tenant):
    breads = tree(tenant, "Breads")
    loaves = tree(tenant, "Breads", "Loaves")
    ProductFactory(category=loaves, tenant=tenant)
    assert api.delete(f"{CATEGORIES}/{breads.pk}").json()["code"] == "category_in_use"
    assert api.delete(f"{CATEGORIES}/{loaves.pk}").status_code == 400
    empty = tree(tenant, "Old")
    assert api.delete(f"{CATEGORIES}/{empty.pk}").status_code == 204
    assert not Category.objects.filter(pk=empty.pk).exists()


def test_delete_empty_categories_tidies_whole_branches(api, tenant):
    tree(tenant, "Old", "Older", "Oldest")
    kept = tree(tenant, "Breads", "Loaves")
    ProductFactory(category=kept, tenant=tenant)
    assert api.post(f"{CATEGORIES}/delete-empty").json() == {"deleted": 3}
    assert sorted(Category.objects.values_list("name", flat=True)) == ["Breads", "Loaves"]


def test_customers_and_other_wholesalers_cant_change_categories(client, tenant):
    category = tree(tenant, "Breads")
    assert cafe_api(client, tenant).delete(f"{CATEGORIES}/{category.pk}").status_code == 403
    other = staff_api(client, TenantFactory())
    assert other.delete(f"{CATEGORIES}/{category.pk}").status_code == 404
    assert other.post(f"{CATEGORIES}/delete-empty").json() == {"deleted": 0}
    assert Category.objects.filter(pk=category.pk).exists()


def test_extra_categories_are_set_on_the_product(api, tenant):
    product = VariantFactory(product__category=tree(tenant, "Breads")).product
    vegan = tree(tenant, "Dietary", "Vegan")
    theirs = CategoryFactory(tenant=TenantFactory())
    url = f"/api/v1/catalog/products/{product.pk}"
    assert api.patch(url, {"extra_categories": [theirs.pk]}).status_code == 400
    assert api.patch(url, {"extra_categories": [vegan.pk, product.category_id]}).json()[
        "extra_categories"
    ] == [
        vegan.pk
    ]  # the main category isn't repeated


def test_admin_category_filter_includes_subcategories(api, tenant):
    VariantFactory(
        product__category=tree(tenant, "Breads", "Loaves", "Sourdough"), product__name="Rye"
    )
    VariantFactory(product__category=tree(tenant, "Cakes"), product__name="Mud cake")
    breads = tree(tenant, "Breads")
    data = api.get("/api/v1/catalog/products", category=breads.pk).json()
    assert [p["name"] for p in data] == ["Rye"]


# --- Cutoffs --------------------------------------------------------------------------------


def test_cutoff_comes_from_the_nearest_category_that_sets_one(tenant):
    breads = tree(tenant, "Breads")
    breads.cutoff_days_before, breads.cutoff_time = 2, time(11, 0)
    breads.save()
    variant = VariantFactory(product__category=tree(tenant, "Breads", "Loaves", "Sourdough"))
    rule = cutoff_rule(variant)
    assert (rule.days_before, rule.at, rule.source) == (2, time(11, 0), "category")

    loaves = tree(tenant, "Breads", "Loaves")
    loaves.cutoff_days_before, loaves.cutoff_time = 1, time(15, 0)
    loaves.save()
    variant.refresh_from_db()
    assert cutoff_rule(variant).days_before == 1


# --- What customers see ---------------------------------------------------------------------


def test_customers_get_the_tree_in_order_with_empty_parents_included(client, tenant):
    sourdough = tree(tenant, "Breads", "Loaves", "Sourdough")
    VariantFactory(product__category=sourdough, product__name="Rye")
    VariantFactory(product__category=tree(tenant, "Breads"), product__name="Damper")
    tree(tenant, "Empty branch", "Nothing here")
    data = cafe_api(client, tenant).get(BROWSE).json()
    breads, loaves = tree(tenant, "Breads"), tree(tenant, "Breads", "Loaves")
    assert [(c["name"], c["parent"]) for c in data] == [
        ("Breads", None), ("Loaves", breads.pk), ("Sourdough", loaves.pk),
    ]  # fmt: skip
    assert [p["name"] for p in data[0]["products"]] == ["Damper"]
    assert data[1]["products"] == []


def test_a_switched_off_parent_hides_everything_under_it(client, tenant):
    VariantFactory(product__category=tree(tenant, "Breads", "Loaves"), product__name="Rye")
    Category.objects.filter(name="Breads").update(is_active=False)
    assert cafe_api(client, tenant).get(BROWSE).json() == []


def test_a_product_shows_in_its_extra_categories_too(client, tenant):
    product = VariantFactory(product__category=tree(tenant, "Breads"), product__name="Rye").product
    product.extra_categories.add(tree(tenant, "Dietary", "Vegan"), tree(tenant, "Hidden"))
    Category.objects.filter(name="Hidden").update(is_active=False)
    data = cafe_api(client, tenant).get(BROWSE).json()
    shown = {c["name"]: [p["name"] for p in c["products"]] for c in data}
    assert shown == {"Breads": ["Rye"], "Dietary": [], "Vegan": ["Rye"]}


def test_a_hidden_main_category_hides_the_product_even_with_extra_ones(client, tenant):
    product = VariantFactory(product__category=tree(tenant, "Breads"), product__name="Rye").product
    product.extra_categories.add(tree(tenant, "Vegan"))
    Category.objects.filter(name="Breads").update(is_active=False)
    assert cafe_api(client, tenant).get(BROWSE).json() == []


# --- Importing paths ------------------------------------------------------------------------


HEADER = "sku,product,variant,unit,price_ex_gst,gst,category,extra_categories\n"


def send(api, url, rows):
    file = SimpleUploadedFile("p.csv", (HEADER + rows).encode(), content_type="text/csv")
    return api.post(url, {"file": file}, format="multipart").json()


def test_import_builds_the_tree_and_extra_categories(api, tenant):
    rows = (
        "R1,Rye,Loaf,each,6,no,Breads/Loaves/Sourdough,Dietary/Vegan;Best sellers\n"
        "R2,Damper,Loaf,each,5,no,Breads,\n"
    )
    preview = send(api, PREVIEW, rows)
    assert preview["categories_created"] == [
        "Breads", "Breads / Loaves", "Breads / Loaves / Sourdough", "Dietary", "Dietary / Vegan",
        "Best sellers",
    ]  # fmt: skip
    assert send(api, COMMIT, rows)["imported"] is True
    rye = Product.objects.get(name="Rye")
    assert rye.category.path == "Breads / Loaves / Sourdough"
    assert sorted(c.path for c in rye.extra_categories.all()) == ["Best sellers", "Dietary / Vegan"]
    assert Category.objects.filter(tenant=tenant, name="Breads").count() == 1

    again = send(api, PREVIEW, rows)
    assert again["variants_unchanged"] == 2 and again["categories_created"] == []


def test_import_moves_products_and_refuses_four_levels(api, tenant):
    send(api, COMMIT, "R1,Rye,Loaf,each,6,no,Breads – Loaves,\n")
    data = send(api, PREVIEW, "R1,Rye,Loaf,each,6,no,Breads/Loaves,\n")
    assert data["variants_updated"] == 1
    bad = send(api, PREVIEW, "R2,Bad,Loaf,each,6,no,A/B/C/D,\n")
    assert bad["can_import"] is False and bad["errors"][0]["column"] == "category"
