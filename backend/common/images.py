"""Safe image uploads: check that it really is an image, shrink it, and save a clean copy.

Why so careful: an upload is a file a stranger controls. We never keep the original bytes.
- The type is decided by opening the file with Pillow, never by its name or Content-Type.
- Only JPEG, PNG and WebP. SVG is refused: it's a document that can carry scripts.
- Size limits on the file and on its pixels (a tiny file can claim to be 50,000 x 50,000
  pixels and use gigabytes of memory when opened, a "decompression bomb").
- The picture is redrawn and saved as a new WebP file. That drops metadata (e.g. the GPS
  location phones put in photos) and anything hidden inside the original file.
- A random file name, so names can't be guessed or clash.
"""

import io
import uuid

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
NOT_AN_IMAGE = "Upload a JPG, PNG or WebP image."
DEFAULT_MAX_PIXELS = 40_000_000  # e.g. 8000 x 5000, far more than any logo or cover needs

# Pillow's own bomb guard, as a second lock (it errors at twice this number).
Image.MAX_IMAGE_PIXELS = DEFAULT_MAX_PIXELS


def clean_image(
    upload, *, max_bytes: int, max_side: int, max_pixels: int = DEFAULT_MAX_PIXELS
) -> ContentFile:
    """Return a new WebP file made from `upload`, at most `max_side` pixels wide and tall.

    Raises ValidationError with a message for the person uploading.
    """
    if upload.size > max_bytes:
        raise ValidationError(
            f"That image is too big. Keep it under {max_bytes // (1024 * 1024)} MB."
        )
    try:
        # 1. Read only the header: format and claimed size, before decoding any pixels.
        upload.seek(0)
        with Image.open(upload) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise ValidationError(NOT_AN_IMAGE)
            width, height = probe.size
            if width * height > max_pixels:
                raise ValidationError("That image has too many pixels. Use a smaller one.")
            probe.verify()  # checks the file's structure without decoding everything
        # 2. Decode it for real (verify() leaves the file unusable, so open it again).
        upload.seek(0)
        with Image.open(upload) as original:
            original.seek(0)  # animated images: the first frame only
            original.load()
            picture = ImageOps.exif_transpose(original)  # phone photos: turn the right way up
            picture.thumbnail((max_side, max_side))
            transparent = picture.mode in ("RGBA", "LA") or (
                picture.mode == "P" and "transparency" in picture.info
            )
            picture = picture.convert("RGBA" if transparent else "RGB")
            # 3. Save a brand new file. No exif= argument, so no metadata is carried over.
            out = io.BytesIO()
            picture.save(out, "WEBP", quality=86, method=4)
    except ValidationError:
        raise
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        SyntaxError,
        ValueError,
    ) as error:
        raise ValidationError(NOT_AN_IMAGE) from error
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex}.webp")


def store_image(instance, field: str, upload, *, max_bytes: int, max_side: int) -> None:
    """Put a clean copy of `upload` in instance.<field> (an ImageField) and save that field.

    The old file is deleted after the database change is committed, so a failed save never
    leaves the record pointing at a missing file.
    """
    from django.core.files.storage import default_storage
    from django.db import transaction

    content = clean_image(upload, max_bytes=max_bytes, max_side=max_side)
    old = getattr(instance, field).name
    getattr(instance, field).save(content.name, content, save=False)
    instance.save(update_fields=[field, "updated_at"])
    if old:
        transaction.on_commit(lambda: default_storage.delete(old))


def clear_image(instance, field: str) -> bool:
    """Remove instance.<field>'s picture. Returns False if there was none."""
    from django.core.files.storage import default_storage
    from django.db import transaction

    old = getattr(instance, field).name
    if not old:
        return False
    setattr(instance, field, "")
    instance.save(update_fields=[field, "updated_at"])
    transaction.on_commit(lambda: default_storage.delete(old))
    return True
