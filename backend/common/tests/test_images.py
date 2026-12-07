"""common/images.py: only real images get in, and what's stored is always a clean copy."""

import io

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from common.images import clean_image
from common.tests.images import image_upload

LIMITS = {"max_bytes": 1024 * 1024, "max_side": 100}


def opened(content):
    return Image.open(io.BytesIO(content.read()))


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_accepts_png_jpeg_webp_and_saves_webp(fmt):
    content = clean_image(image_upload(fmt), **LIMITS)
    assert content.name.endswith(".webp") and len(content.name) == 37  # random hex + .webp
    assert opened(content).format == "WEBP"


def test_shrinks_to_max_side_and_keeps_shape():
    picture = opened(clean_image(image_upload(size=(400, 200)), **LIMITS))
    assert picture.size == (100, 50)


def test_keeps_transparency():
    picture = opened(clean_image(image_upload(mode="RGBA"), **LIMITS))
    assert picture.mode == "RGBA"


def test_drops_metadata_like_gps():
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # camera make
    exif[0x8825] = {2: (33.0, 52.0, 0.0)}  # GPS block
    upload = image_upload("JPEG", exif=exif.tobytes())
    picture = opened(clean_image(upload, **LIMITS))
    assert not picture.getexif()


@pytest.mark.parametrize("fmt", ["GIF", "BMP"])
def test_other_image_formats_are_refused(fmt):
    with pytest.raises(ValidationError):
        clean_image(image_upload(fmt), **LIMITS)


def test_svg_is_refused():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
    with pytest.raises(ValidationError):
        clean_image(SimpleUploadedFile("logo.svg", svg, "image/svg+xml"), **LIMITS)


def test_a_renamed_non_image_is_refused():
    fake = SimpleUploadedFile("photo.png", b"<html><script>alert(1)</script></html>", "image/png")
    with pytest.raises(ValidationError):
        clean_image(fake, **LIMITS)


def test_a_broken_image_is_refused():
    data = image_upload("PNG").read()
    broken = SimpleUploadedFile("pic.png", data[: len(data) // 2], "image/png")
    with pytest.raises(ValidationError):
        clean_image(broken, **LIMITS)


def test_too_many_bytes_is_refused():
    with pytest.raises(ValidationError, match="too big"):
        clean_image(image_upload(), max_bytes=10, max_side=100)


def test_too_many_pixels_is_refused_before_decoding():
    with pytest.raises(ValidationError, match="too many pixels"):
        clean_image(image_upload(size=(200, 200)), **LIMITS, max_pixels=1000)
