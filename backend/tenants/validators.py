import re

from django.core.exceptions import ValidationError

# Subdomains we keep for ourselves, so no wholesaler can take them.
RESERVED_SLUGS = {
    "www", "api", "app", "admin", "django-admin", "mail", "email", "smtp", "static",
    "media", "assets", "cdn", "help", "support", "docs", "blog", "status", "billing",
    "login", "signup", "vendoloop", "test", "staging", "dev",
}  # fmt: skip

SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
HEX_COLOR_PATTERN = re.compile(r"^#[0-9A-Fa-f]{6}$")
ABN_WEIGHTS = (10, 1, 3, 5, 7, 9, 11, 13, 15, 17, 19)


def validate_tenant_slug(value: str) -> None:
    """A slug becomes a subdomain: lowercase letters, digits and hyphens, max 63 characters."""
    if not SLUG_PATTERN.match(value):
        raise ValidationError(
            "Use lowercase letters, numbers and hyphens only (no hyphen at the start or end)."
        )
    if value in RESERVED_SLUGS:
        raise ValidationError(f"'{value}' is reserved. Please choose another.")


def validate_abn(value: str) -> None:
    """Checks an Australian Business Number using the ATO checksum.

    Subtract 1 from the first digit, multiply each digit by its weight, and the total
    must divide evenly by 89. Stored as 11 digits with no spaces.
    """
    if not re.fullmatch(r"\d{11}", value):
        raise ValidationError("An ABN is 11 digits, with no spaces.")
    digits = [int(d) for d in value]
    digits[0] -= 1
    if sum(d * w for d, w in zip(digits, ABN_WEIGHTS, strict=True)) % 89 != 0:
        raise ValidationError("That doesn't look like a valid ABN. Please check the number.")


def validate_hex_color(value: str) -> None:
    if not HEX_COLOR_PATTERN.match(value):
        raise ValidationError("Use a hex colour like #C2410C.")
