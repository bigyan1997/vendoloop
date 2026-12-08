import pytest
from django.core.exceptions import ValidationError

from common.validators import normalise_abn, validate_abn
from tenants.services import create_tenant
from tenants.validators import validate_hex_color, validate_tenant_slug


def test_valid_abn_passes():
    validate_abn("51824753556")  # the ATO's published example ABN


@pytest.mark.parametrize("abn", ["51824753557", "5182475355", "51 824 753 556", "abcdefghijk"])
def test_invalid_abns_fail(abn):
    with pytest.raises(ValidationError):
        validate_abn(abn)


@pytest.mark.parametrize(
    "typed", ["51 824 753 556", "51-824-753-556", "51.824.753.556", " 51824753556 "]
)
def test_abns_are_accepted_however_they_are_typed(typed):
    assert normalise_abn(typed) == "51824753556"
    validate_abn(normalise_abn(typed))


def test_a_wrong_digit_says_so_clearly():
    with pytest.raises(ValidationError, match="one of the digits may be wrong"):
        validate_abn("51824753557")


@pytest.mark.parametrize("slug", ["acme", "northside-provisions", "a1"])
def test_valid_slugs_pass(slug):
    validate_tenant_slug(slug)


@pytest.mark.parametrize("slug", ["Acme", "-acme", "acme-", "ac_me", "www", "api", "a" * 64])
def test_invalid_or_reserved_slugs_fail(slug):
    with pytest.raises(ValidationError):
        validate_tenant_slug(slug)


def test_hex_colour():
    validate_hex_color("#C2410C")
    with pytest.raises(ValidationError):
        validate_hex_color("orange")


@pytest.mark.django_db
def test_create_tenant_validates_before_saving():
    with pytest.raises(ValidationError):
        create_tenant(name="Bad", slug="www")

    tenant = create_tenant(name="Acme Bakery", slug="acme", abn="51824753556")
    assert tenant.plan.code == "growth"
