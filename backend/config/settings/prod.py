"""Production settings (Railway). DJANGO_SETTINGS_MODULE=config.settings.prod"""

from .base import *  # noqa: F403

DEBUG = False

# Always on in production, whatever the environment says (also checked at startup).
RATE_LIMITS_ENABLED = True

# Railway sits behind a proxy that terminates HTTPS.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
# Lets the domain be submitted to the browsers' HSTS preload list (hstspreload.org). Sending the
# header does nothing by itself; submitting is a manual step, and hard to undo, so do it only
# once every subdomain serves HTTPS. See docs/security.md.
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_HTTPONLY = True

# Stored secrets can't be encrypted without this; refuse to start rather than run unprotected.
if not FIELD_ENCRYPTION_KEY:  # noqa: F405
    raise RuntimeError("FIELD_ENCRYPTION_KEY must be set in production.")
