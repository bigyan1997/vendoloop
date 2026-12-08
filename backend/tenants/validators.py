import re

from django.core.exceptions import ValidationError

from common.richtext import clean, simple

# The landing page's "About you" section: text, lists and links (common/richtext.py).
LANDING_ABOUT = simple("About section", max_text=3000)


def validate_landing_about(value) -> None:
    clean(value, LANDING_ABOUT)


# Subdomains we keep for ourselves, so no wholesaler can take them.
RESERVED_SLUGS = {
    "www", "api", "app", "admin", "django-admin", "mail", "email", "smtp", "static",
    "media", "assets", "cdn", "help", "support", "docs", "blog", "status", "billing",
    "login", "signup", "vendoloop", "test", "staging", "dev",
}  # fmt: skip

SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")


def validate_tenant_slug(value: str) -> None:
    """A slug becomes a subdomain: lowercase letters, digits and hyphens, max 63 characters."""
    if not SLUG_PATTERN.match(value):
        raise ValidationError(
            "Use lowercase letters, numbers and hyphens only (no hyphen at the start or end)."
        )
    if value in RESERVED_SLUGS:
        raise ValidationError(f"'{value}' is reserved. Please choose another.")


def validate_hex_color(value: str) -> None:
    if not HEX_COLOR_PATTERN.match(value):
        raise ValidationError("Use a hex colour like #C2410C.")


MAX_DELIVERY_AREAS = 20
DELIVERY_AREA_TEXT_MAX = 80


def validate_delivery_areas(value) -> None:
    """The landing page's "where we deliver" list: [{"area": "Inner West", "days": "Mon - Sat"}].

    Typed in by the wholesaler until real delivery zones exist (phase 2). Shown publicly, so
    the shape is strict: only these two short text keys, nothing else gets stored.
    """
    if not isinstance(value, list):
        raise ValidationError("Must be a list of areas.")
    if len(value) > MAX_DELIVERY_AREAS:
        raise ValidationError(f"Up to {MAX_DELIVERY_AREAS} areas.")
    for row in value:
        if not isinstance(row, dict) or set(row) != {"area", "days"}:
            raise ValidationError('Each area needs exactly "area" and "days".')
        if not all(isinstance(row[k], str) for k in ("area", "days")):
            raise ValidationError("Area and days must be text.")
        if not row["area"].strip():
            raise ValidationError("Each row needs an area name.")
        if any(len(row[k]) > DELIVERY_AREA_TEXT_MAX for k in ("area", "days")):
            raise ValidationError(
                f"Keep each area and days under {DELIVERY_AREA_TEXT_MAX} characters."
            )


WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def validate_delivery_weekdays(value) -> None:
    """Days of the week the wholesaler delivers: [0, 1, 2, 3, 4] = Monday to Friday."""
    if (
        not isinstance(value, list)
        or not value
        or len(set(value)) != len(value)
        or not all(isinstance(d, int) and not isinstance(d, bool) and 0 <= d <= 6 for d in value)
    ):
        raise ValidationError("Choose at least one delivery day.")
