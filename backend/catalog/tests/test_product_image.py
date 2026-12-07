"""Product photos: admins upload, customers see them, other wholesalers can't touch them."""

import pytest
from django.core.files.storage import default_storage

from accounts.models import AuditEvent
from catalog.tests.factories import CategoryFactory, ProductFactory, VariantFactory
from catalog.tests.helpers import cafe_api, staff_api
from common.tests.images import image_upload
from tenants.tests.factories import TenantFactory

pytestmark = pytest.mark.django_db

BROWSE = "/api/v1/catalog/browse"


def url(product):
    return f"/api/v1/catalog/products/{product.pk}/image"


@pytest.fixture
def tenant():
    return TenantFactory()


@pytest.fixture
def product(tenant):
    return VariantFactory(product__category=CategoryFactory(tenant=tenant)).product


def upload(api, product, file=None):
    return api.post(
        url(product), {"file": file or image_upload("JPEG", size=(2000, 1000))}, format="multipart"
    )


def test_staff_upload_and_customers_see_it(client, tenant, product):
    r = upload(staff_api(client, tenant), product)
    assert r.status_code == 200, r.json()
    photo = r.json()["photo_url"]
    assert photo.startswith(f"/api/media/tenants/{tenant.pk}/products/") and photo.endswith(".webp")
    product.refresh_from_db()
    assert max(product.image.width, product.image.height) == 1200  # shrunk
    assert AuditEvent.objects.filter(action="catalog.product.image_updated").exists()

    browse = cafe_api(client, tenant).get(BROWSE).json()
    assert browse[0]["products"][0]["image_url"] == photo


def test_uploaded_photo_wins_over_an_outside_address(client, tenant, product):
    product.image_url = "https://res.cloudinary.com/demo/image/upload/bread.jpg"
    product.save()
    photo = upload(staff_api(client, tenant), product).json()["photo_url"]
    browse = cafe_api(client, tenant).get(BROWSE).json()
    assert browse[0]["products"][0]["image_url"] == photo


def test_replace_and_remove_clean_up_files(client, tenant, product):
    api = staff_api(client, tenant)
    upload(api, product)
    product.refresh_from_db()
    first = product.image.name
    upload(api, product)
    product.refresh_from_db()
    assert not default_storage.exists(first)
    second = product.image.name
    r = api.delete(url(product))
    assert r.status_code == 200 and r.json()["photo_url"] is None
    assert not default_storage.exists(second)


def test_not_an_image_is_refused(client, tenant, product):
    from django.core.files.uploadedfile import SimpleUploadedFile

    fake = SimpleUploadedFile("bread.jpg", b"%PDF-1.4 not a photo", "image/jpeg")
    r = upload(staff_api(client, tenant), product, fake)
    assert r.status_code == 400 and r.json()["file"]
    product.refresh_from_db()
    assert not product.image


def test_customers_cannot_upload(client, tenant, product):
    assert upload(cafe_api(client, tenant), product).status_code == 403


def test_another_wholesalers_product_is_not_found(client, tenant):
    theirs = ProductFactory(category=CategoryFactory(tenant=TenantFactory()))
    api = staff_api(client, tenant)
    assert upload(api, theirs).status_code == 404
    assert api.delete(url(theirs)).status_code == 404
    theirs.refresh_from_db()
    assert not theirs.image
