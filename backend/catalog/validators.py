from django.core.exceptions import ValidationError

from common.richtext import clean, simple

# A product's formatted description: text, lists and links (common/richtext.py).
PRODUCT_DESCRIPTION = simple("description", max_text=2000)


def validate_description(value) -> None:
    clean(value, PRODUCT_DESCRIPTION)


# Images come from Cloudinary only. The app's Content-Security-Policy (frontend/vercel.json)
# blocks images from anywhere else, and it stops admins pointing cafés at random sites.
# TODO(phase1): upload straight to Cloudinary from the admin instead of pasting a URL.
IMAGE_URL_PREFIX = "https://res.cloudinary.com/"


def validate_image_url(value: str) -> None:
    if value and not value.startswith(IMAGE_URL_PREFIX):
        raise ValidationError(f"Images must be hosted on Cloudinary ({IMAGE_URL_PREFIX}...).")
