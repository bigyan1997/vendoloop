"""Pages: owner edits, staff look, visitors see published pages only, plans limit how many."""

import pytest
from django.core.files.storage import default_storage

from accounts.models import AuditEvent, Role
from catalog.tests.helpers import cafe_api, staff_api
from common.tests.images import image_upload
from pages.models import Page, PageImage
from tenants.tests.factories import PlanFactory, TenantFactory

pytestmark = pytest.mark.django_db

PAGES = "/api/v1/pages/"
CONFIG = "/api/v1/tenant-config"


def page_url(page_id):
    return f"/api/v1/pages/{page_id}"


@pytest.fixture
def tenant():
    return TenantFactory(plan=PlanFactory(limits={"pages": 2}))


def owner(client, tenant):
    return staff_api(client, tenant, role=Role.TENANT_OWNER)


HI = {
    "type": "doc",
    "content": [
        {"type": "heading", "attrs": {"level": 2}, "content": [{"type": "text", "text": "Hi"}]}
    ],
}


def doc(*nodes):
    return {"type": "doc", "content": list(nodes)}


def new_page(api, **extra):
    data = {
        "title": "About us",
        "slug": "about-us",
        "content": HI,
        **extra,
    }
    return api.post(PAGES, data)


def public(client, tenant, slug):
    return client.get(f"/api/v1/pages/public/{slug}", HTTP_HOST=f"{tenant.slug}.localhost")


def test_owner_creates_a_draft_that_visitors_cannot_see(client, tenant):
    r = new_page(owner(client, tenant))
    assert r.status_code == 201, r.json()
    assert r.json()["status"] == "draft"
    assert AuditEvent.objects.filter(action="pages.page.created", tenant=tenant).exists()
    client.logout()
    assert public(client, tenant, "about-us").status_code == 404
    assert client.get(CONFIG, HTTP_HOST=f"{tenant.slug}.localhost").json()["menu"] == []


def test_published_page_is_public_and_in_the_menu(client, tenant):
    api = owner(client, tenant)
    page = new_page(api, status="published").json()
    new_page(
        api, title="Delivery", slug="delivery", status="published", in_header=False, in_footer=True
    )
    client.logout()
    r = public(client, tenant, "about-us")
    assert r.status_code == 200
    assert r.json() == {
        "title": "About us",
        "slug": "about-us",
        "content": HI,
    }
    menu = client.get(CONFIG, HTTP_HOST=f"{tenant.slug}.localhost").json()["menu"]
    assert [m["slug"] for m in menu] == ["about-us", "delivery"]
    assert menu[1] == {
        "title": "Delivery",
        "slug": "delivery",
        "in_header": False,
        "in_footer": True,
    }
    assert page["position"] == 0


def test_plan_limit_counts_drafts_too(client, tenant):
    api = owner(client, tenant)
    assert new_page(api).status_code == 201
    assert new_page(api, slug="two").status_code == 201
    r = new_page(api, slug="three")
    assert r.status_code == 403
    assert r.json()["code"] == "plan_limit_reached"


def test_unlimited_plan(client):
    tenant = TenantFactory(plan=PlanFactory(limits={"pages": None}))
    api = owner(client, tenant)
    for n in range(5):
        assert new_page(api, slug=f"p{n}").status_code == 201


def test_address_must_be_unique_here_but_not_across_wholesalers(client, tenant):
    api = owner(client, tenant)
    new_page(api)
    r = new_page(api)
    assert r.status_code == 400 and r.json()["code"] == "slug_taken"
    other = TenantFactory(plan=PlanFactory(limits={"pages": 5}))
    assert new_page(owner(client, other)).status_code == 201


@pytest.mark.parametrize("slug", ["About Us", "about_us", "-about", "about--us", "../admin", ""])
def test_bad_addresses_are_refused(client, tenant, slug):
    r = new_page(owner(client, tenant), slug=slug)
    assert r.status_code == 400 and "slug" in r.json()


def test_staff_can_look_but_not_change(client, tenant):
    page = new_page(owner(client, tenant)).json()
    staff = staff_api(client, tenant)
    assert staff.get(PAGES).status_code == 200
    assert new_page(staff, slug="mine").status_code == 403
    assert staff.patch(page_url(page["id"]), {"title": "x"}).status_code == 403
    assert staff.delete(page_url(page["id"])).status_code == 403


def test_customers_cannot_see_the_admin_side(client, tenant):
    api = cafe_api(client, tenant)
    assert api.get(PAGES).status_code == 403
    assert new_page(api).status_code == 403


def test_another_wholesalers_pages_are_invisible(client, tenant):
    other = TenantFactory(plan=PlanFactory(limits={"pages": 5}))
    theirs = new_page(owner(client, other), status="published").json()
    api = owner(client, tenant)
    assert api.get(page_url(theirs["id"])).status_code == 404
    assert api.patch(page_url(theirs["id"]), {"title": "Mine"}).status_code == 404
    assert api.delete(page_url(theirs["id"])).status_code == 404
    assert api.get(PAGES).json() == []
    client.logout()
    assert public(client, tenant, "about-us").status_code == 404  # their page, not on our site


def test_photos_upload_show_and_get_tidied(client, tenant):
    api = owner(client, tenant)
    page = new_page(api, status="published").json()
    up = api.post(
        f"{page_url(page['id'])}/images",
        {"file": image_upload("JPEG", size=(3000, 2000))},
        format="multipart",
    )
    assert up.status_code == 201, up.json()
    photo = up.json()
    assert photo["url"].startswith(f"/api/media/tenants/{tenant.pk}/pages/")
    attrs = {"image": photo["id"], "alt": "Our van", "caption": "Out at 5 am"}
    # The editor sends back the url it was given; the server drops it and keeps the id.
    sent = doc({"type": "photo", "attrs": {**attrs, "url": "https://evil.example/x.png"}})
    r = api.patch(page_url(page["id"]), {"content": sent})
    assert r.status_code == 200
    assert Page.objects.get(pk=page["id"]).content == doc({"type": "photo", "attrs": attrs})
    assert r.json()["content"]["content"][0]["attrs"] == {**attrs, "url": photo["url"]}
    client.logout()
    shown = public(client, tenant, "about-us").json()["content"]["content"]
    assert shown == [
        {
            "type": "photo",
            "attrs": {"url": photo["url"], "alt": "Our van", "caption": "Out at 5 am"},
        }
    ]

    # Taking the photo block out deletes the photo and its file.
    api = owner(client, tenant)
    name = PageImage.objects.get(pk=photo["id"]).image.name
    assert api.patch(page_url(page["id"]), {"content": doc()}).status_code == 200
    assert not PageImage.objects.filter(pk=photo["id"]).exists()
    assert not default_storage.exists(name)


def test_photo_from_another_page_cannot_be_used(client, tenant):
    api = owner(client, tenant)
    a = new_page(api).json()
    b = new_page(api, slug="b").json()
    photo = api.post(
        f"{page_url(a['id'])}/images", {"file": image_upload()}, format="multipart"
    ).json()
    node = {"type": "photo", "attrs": {"image": photo["id"], "alt": "", "caption": ""}}
    r = api.patch(page_url(b["id"]), {"content": doc(node)})
    assert r.status_code == 400 and r.json()["code"] == "unknown_image"


def test_not_an_image_is_refused(client, tenant):
    from django.core.files.uploadedfile import SimpleUploadedFile

    api = owner(client, tenant)
    page = new_page(api).json()
    fake = SimpleUploadedFile("van.png", b"<svg onload=alert(1)>", "image/png")
    r = api.post(f"{page_url(page['id'])}/images", {"file": fake}, format="multipart")
    assert r.status_code == 400 and r.json()["file"]


def test_deleting_a_page_deletes_its_photos(client, tenant):
    api = owner(client, tenant)
    page = new_page(api).json()
    photo = api.post(
        f"{page_url(page['id'])}/images", {"file": image_upload()}, format="multipart"
    ).json()
    name = PageImage.objects.get(pk=photo["id"]).image.name
    assert api.delete(page_url(page["id"])).status_code == 204
    assert not Page.objects.filter(pk=page["id"]).exists()
    assert not default_storage.exists(name)
    assert AuditEvent.objects.filter(action="pages.page.deleted", tenant=tenant).exists()


def test_reorder(client, tenant):
    api = owner(client, tenant)
    a = new_page(api, status="published").json()
    b = new_page(api, slug="b", title="B", status="published").json()
    r = api.put("/api/v1/pages/order", {"ids": [b["id"], a["id"]]})
    assert [p["id"] for p in r.json()] == [b["id"], a["id"]]
    assert api.put("/api/v1/pages/order", {"ids": [a["id"]]}).status_code == 400  # must list all
    assert api.put("/api/v1/pages/order", {"ids": [a["id"], a["id"]]}).status_code == 400


def test_dashboard_shows_page_usage(client, tenant):
    api = owner(client, tenant)
    new_page(api)
    usage = api.get("/api/v1/tenant-settings/overview").json()["usage"]["pages"]
    assert usage == {"used": 1, "limit": 2}


def test_a_photo_whose_file_is_gone_is_left_out(client, tenant):
    api = owner(client, tenant)
    page = new_page(api, status="published").json()
    photo = api.post(
        f"{page_url(page['id'])}/images", {"file": image_upload()}, format="multipart"
    ).json()
    node = {"type": "photo", "attrs": {"image": photo["id"], "alt": "", "caption": ""}}
    api.patch(page_url(page["id"]), {"content": doc(node, HI["content"][0])})
    PageImage.objects.filter(pk=photo["id"]).delete()
    client.logout()
    shown = public(client, tenant, "about-us").json()["content"]["content"]
    assert [n["type"] for n in shown] == ["heading"]


def test_bad_content_is_refused_with_a_message(client, tenant):
    api = owner(client, tenant)
    page = new_page(api).json()
    evil = doc(
        {
            "type": "paragraph",
            "content": [
                {
                    "type": "text",
                    "text": "click",
                    "marks": [{"type": "link", "attrs": {"href": "javascript:alert(1)"}}],
                }
            ],
        }
    )
    r = api.patch(page_url(page["id"]), {"content": evil})
    assert r.status_code == 400 and "can't be used as a link" in r.json()["content"][0]
    r = api.patch(page_url(page["id"]), {"content": [{"type": "heading", "text": "old"}]})
    assert r.status_code == 400
