"""Settings for pytest. Same as dev, but faster and with no real emails."""

from .dev import *  # noqa: F403

# Argon2 is deliberately slow. Tests don't need that, so use a fast hasher.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
