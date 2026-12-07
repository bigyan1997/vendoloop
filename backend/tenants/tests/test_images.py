"""Logo and landing cover uploads: owner only, this wholesaler only, old files cleaned up."""

import pytest
from django.core.files.storage import default_storage

from accounts.models import AuditEvent, Role
from catalog.tests.helpers import cafe_api, staff_api
from common.tests.images import image_upload
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

LOGO = "/api/v1/tenant-settings/logo"
COVER = "/api/v1/tenant-settings/cover"
CONFIG = "/api/v1/tenant-config"


@pytest.fixture
def tenant():
    return TenantFactory()


def owner(client, tenant):
    return staff_api(client, tenant, role=Role.TENANT_OWNER)


def upload(api, url, file=None):
    return api.post(url, {"file": file or image_upload()}, format="multipart")


def test_owner_uploads_logo_and_it_shows_publicly(client, tenant):
    r = upload(owner(client, tenant), LOGO)
    assert r.status_code == 200, r.json()
    url = r.json()["logo_url"]
    assert url.startswith(f"/api/media/tenants/{tenant.pk}/logo/") and url.endswith(".webp")
    tenant.refresh_from_db()
    assert default_storage.exists(tenant.logo.name)
    assert client.get(CONFIG, HTTP_HOST=f"{tenant.slug}.localhost").json()["logo_url"] == url
    assert AuditEvent.objects.filter(action="tenant.logo.updated", tenant=tenant).exists()


def test_replacing_deletes_the_old_file(client, tenant):
    api = owner(client, tenant)
    upload(api, LOGO)
    tenant.refresh_from_db()
    first = tenant.logo.name
    upload(api, LOGO)
    tenant.refresh_from_db()
    assert tenant.logo.name != first
    assert not default_storage.exists(first)


def test_remove_goes_back_to_initials(client, tenant):
    api = owner(client, tenant)
    upload(api, LOGO)
    tenant.refresh_from_db()
    name = tenant.logo.name
    r = api.delete(LOGO)
    assert r.status_code == 200 and r.json()["logo_url"] is None
    assert not default_storage.exists(name)
    assert AuditEvent.objects.filter(action="tenant.logo.removed", tenant=tenant).exists()


def test_cover_upload_and_remove(client, tenant):
    api = owner(client, tenant)
    r = upload(api, COVER, image_upload("JPEG", size=(3000, 1500)))
    assert r.status_code == 200, r.json()
    public = client.get(CONFIG, HTTP_HOST=f"{tenant.slug}.localhost").json()
    assert public["landing"]["cover_url"] == r.json()["cover_url"]
    tenant.refresh_from_db()
    assert max(tenant.landing_cover.width, tenant.landing_cover.height) == 2400  # shrunk
    assert api.delete(COVER).json()["cover_url"] is None


def test_not_an_image_is_refused_and_nothing_changes(client, tenant):
    from django.core.files.uploadedfile import SimpleUploadedFile

    fake = SimpleUploadedFile("logo.png", b"<svg onload=alert(1)>", "image/png")
    r = upload(owner(client, tenant), LOGO, fake)
    assert r.status_code == 400
    assert "file" in r.json()
    tenant.refresh_from_db()
    assert not tenant.logo


def test_missing_file_is_a_clear_error(client, tenant):
    r = owner(client, tenant).post(LOGO, {}, format="multipart")
    assert r.status_code == 400
    assert r.json()["file"]


@pytest.mark.parametrize("url", [LOGO, COVER])
def test_staff_and_customers_cannot_upload(client, tenant, url):
    assert upload(staff_api(client, tenant), url).status_code == 403
    assert upload(cafe_api(client, tenant), url).status_code == 403


def test_signed_out_cannot_upload(client, tenant):
    r = client.post(LOGO, {"file": image_upload()}, HTTP_HOST=f"{tenant.slug}.localhost")
    assert r.status_code == 401


def test_only_changes_this_wholesaler(client, tenant):
    other = TenantFactory()
    upload(owner(client, tenant), LOGO)
    other.refresh_from_db()
    assert not other.logo
    assert client.get(CONFIG, HTTP_HOST=f"{other.slug}.localhost").json()["logo_url"] is None
