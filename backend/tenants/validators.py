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
