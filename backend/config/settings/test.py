"""Settings for pytest. Same as dev, but faster and with no real emails."""

from .dev import *  # noqa: F403

# Argon2 is deliberately slow. Tests don't need that, so use a fast hasher.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
# Tests never call outside services. Bot-check and breach-check calls are replaced in
# conftest.py, and have their own tests.
# Safe: tests only.
TURNSTILE_SECRET_KEY = "test-secret"  # nosec B105
# Development switches rate limits off; tests switch them back on so the limits are tested.
RATE_LIMITS_ENABLED = True
# Jobs run straight away inside the test, with no Redis; the cache never touches Redis.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_BROKER_URL = "memory://"
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.db.DatabaseCache",
        "LOCATION": "vendoloop_cache",
    }
}
