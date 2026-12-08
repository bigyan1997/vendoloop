"""Local development settings."""

from .base import *  # noqa: F403
from .base import REST_FRAMEWORK, WAITLIST_NOTIFY_EMAIL, env

DEBUG = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", ".localhost"]

# The browsable API is handy while developing.
REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"] = [
    "rest_framework.renderers.JSONRenderer",
    "rest_framework.renderers.BrowsableAPIRenderer",
]

# Emails are printed in the Django terminal instead of being sent.
EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
# Local http://, so cookies can't be Secure-only here.
REFRESH_COOKIE = {**REFRESH_COOKIE, "secure": False}  # noqa: F405
DEVICE_COOKIE = {**DEVICE_COOKIE, "secure": False}  # noqa: F405
TENANT_URL_TEMPLATE = "http://{slug}.localhost:5174"
PLATFORM_URL = "http://localhost:5174"
# Website waitlist alerts: printed in the terminal like every dev email.
WAITLIST_NOTIFY_EMAIL = WAITLIST_NOTIFY_EMAIL or "team@vendoloop.test"
# Cloudflare's documented test secret: every check passes. Never use in production.
# Safe: public test key.
TURNSTILE_SECRET_KEY = "1x0000000000000000000000000000000AA"  # nosec B105

# A fixed development-only key derived from the dev SECRET_KEY. Production sets its own.
if not FIELD_ENCRYPTION_KEY:  # noqa: F405
    import base64
    import hashlib

    FIELD_ENCRYPTION_KEY = base64.urlsafe_b64encode(
        hashlib.sha256(("dev-field-key:" + SECRET_KEY).encode()).digest()  # noqa: F405
    ).decode()

# Rate limits off while testing locally (sign in, apply, reset passwords as often as you
# like). Turn them on to try them out: RATE_LIMITS=on in backend/.env.
RATE_LIMITS_ENABLED = env.bool("RATE_LIMITS", default=False)

# Background jobs use the local Redis container on port 6380 (see README). The cache stays in
# the database unless REDIS_URL is set, so the site works even when Redis isn't running.
CELERY_BROKER_URL = env("REDIS_URL", default="") or "redis://localhost:6380/0"
