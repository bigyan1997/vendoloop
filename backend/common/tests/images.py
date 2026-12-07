"""Test pictures made in memory (no files in the repo)."""

import io

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image


def image_upload(fmt="PNG", size=(40, 30), name=None, mode="RGB", exif=None) -> SimpleUploadedFile:
    out = io.BytesIO()
    extra = {"exif": exif} if exif is not None else {}
    Image.new(mode, size, (200, 80, 20, 128)[: len(mode)]).save(out, fmt, **extra)
    ext = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp", "GIF": "gif", "BMP": "bmp"}[fmt]
    return SimpleUploadedFile(name or f"pic.{ext}", out.getvalue(), content_type=f"image/{ext}")
