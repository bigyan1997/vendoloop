"""Settings shared by every environment. dev.py and prod.py build on this file."""

from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/

env = environ.Env()
# Read backend/.env if it exists. On Railway the variables come from the dashboard instead.
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env.bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS", default=[])

# Root domain, e.g. vendoloop.com.au. Tenant sites are {slug}.PLATFORM_DOMAIN.
PLATFORM_DOMAIN = env("PLATFORM_DOMAIN", default="localhost")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    # Vendoloop apps
    "common",
    "tenants",
    "accounts",
    "catalog",
    "pricing",
    "pages",
    "orders",
    "standing",
    "marketing",
]

# Our own user model: logs in with email. See accounts/models.py.
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # CSP, Permissions-Policy, CORP and no-store on the API (see common/security_headers.py).
    "common.security_headers.SecurityHeadersMiddleware",
    # Sets request.tenant from the host (acme.vendoloop.com.au -> Acme).
    "tenants.middleware.TenantMiddleware",
]

ROOT_URLCONF = "config.urls"

# Security headers (SecurityMiddleware + XFrameOptionsMiddleware). Written out even where they
# match Django's defaults, so they're visible and a Django upgrade can't quietly change them.
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# DATABASE_URL looks like postgres://user:password@host:port/dbname
DATABASES = {"default": env.db("DATABASE_URL")}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Argon2 is the strongest hasher Django supports. The others stay listed only so any
# older hashes could still be checked (and upgraded to Argon2 on the next login).
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
        "OPTIONS": {"user_attributes": ["email", "full_name"]},
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "accounts.password_validation.BreachedPasswordValidator"},
]

# Store UTC in the database. Business logic uses Sydney time through common/time.py.
LANGUAGE_CODE = "en-au"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Uploaded files (logos, cover photos). Saved on this server's disk for now and served under
# /api/media/, so they ride on the same-host /api forwarding like everything else.
# Only clean, re-saved images are ever stored here (common/images.py).
# TODO(phase3): production needs a persistent place before uploads go live: a Railway volume
# mounted at MEDIA_ROOT, or Cloudinary (a STORAGES["default"] change, no code changes).
MEDIA_URL = "/api/media/"
# Where they are saved. Override with MEDIA_ROOT, e.g. a Railway volume mount path.
MEDIA_ROOT = env.path("MEDIA_ROOT", default=BASE_DIR / "media")

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # Turns DomainError (CutoffPassed, PlanLimitReached, ...) into clean 400/403 JSON.
    "EXCEPTION_HANDLER": "common.errors.api_exception_handler",
    # Bearer tokens only (no session cookies), so there's no CSRF surface on normal API calls.
    "DEFAULT_AUTHENTICATION_CLASSES": ["accounts.authentication.TenantJWTAuthentication"],
    # Everything needs a signed-in user unless a view says otherwise.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
}

# Rate limits (requests per period: s, m, h, d). Read by accounts/throttling.py.
# Rate limits are on everywhere except local development (dev.py switches them off so you
# can test freely). Production forces them on, and a startup check refuses to run without
# them (common/checks.py). The tests keep them on, so the limits stay tested.
RATE_LIMITS_ENABLED = True

THROTTLE_RATES = {
    "login_ip": "20/m",
    "login_email": "20/h",
    "refresh_ip": "60/m",
    "signup_ip": "10/h",
    "signup_email": "5/h",
    "resend_ip": "10/h",
    "resend_email": "3/h",
    "apply_user": "10/h",
    "google_ip": "30/h",
    "invite_ip": "30/h",
    "reset_ip": "10/h",
    "reset_email": "3/h",
    # Safe: a rate limit, not a password.
    "password_change_user": "10/h",  # nosec B105
    "two_factor_ip": "10/m",
    "catalog_import_user": "30/h",
    "two_factor_user": "20/h",
    "admin_reset_user": "20/h",
    "image_upload_user": "30/h",
    "order_place_user": "60/h",
    "order_quote_user": "600/h",
    "waitlist_ip": "10/h",
    "waitlist_email": "3/h",
    # Safe: a rate limit, not a password.
    "password_check_ip": "300/h",  # nosec B105
}

# Cloudflare Turnstile (bot check). Dev uses Cloudflare's official always-pass test keys.
# Production MUST set real keys; with an empty secret every check fails (fails closed).
TURNSTILE_SECRET_KEY = env("TURNSTILE_SECRET_KEY", default="")

# Shared cache in Postgres (rate-limit counters, one-time codes). Works across several
# server processes without Redis. TODO(standing): move to Redis when it's added.
# --- Redis and background jobs (Celery) -------------------------------------------------------
# Redis carries the job queue and, when set, the cache (rate-limit counters, breach checks).
# Production must set REDIS_URL (checked at startup, common/checks.py).
REDIS_URL = env("REDIS_URL", default="")

if REDIS_URL:
    CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "vendoloop_cache",
        }
    }

from celery.schedules import crontab  # noqa: E402

CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_TIMEZONE = "Australia/Sydney"  # the schedule below is in Sydney time
CELERY_ENABLE_UTC = True
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_ACKS_LATE = (
    True  # a job that crashes mid-way is run again (every job is safe to repeat)
)
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 15 * 60
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BEAT_SCHEDULE = {
    "generate-standing-orders": {
        "task": "standing.tasks.generate_standing_orders",
        "schedule": crontab(hour=1, minute=0),  # 1:00 am Sydney
    },
    "lock-orders-at-cutoff": {
        "task": "orders.tasks.lock_due_orders",
        "schedule": crontab(minute="*/5"),
    },
}

# --- Login tokens -------------------------------------------------------------------------
from datetime import timedelta  # noqa: E402

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=10),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=14),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,  # done in accounts/services.py
    "ALGORITHM": "HS256",
    # A separate key from SECRET_KEY, so each can be rotated on its own.
    "SIGNING_KEY": env("JWT_SIGNING_KEY", default=SECRET_KEY),
    "AUTH_HEADER_TYPES": ("Bearer",),
}

REFRESH_COOKIE = {
    "name": "vl_refresh",
    # Only sent to the account endpoints, never to the rest of the API.
    "path": "/api/v1/accounts/",
    "secure": env.bool("COOKIE_SECURE", default=True),
    "samesite": "Strict",
}
DEVICE_COOKIE = {
    "name": "vl_device",
    "path": "/",
    "secure": env.bool("COOKIE_SECURE", default=True),
    "samesite": "Lax",
    "max_age": 60 * 60 * 24 * 400,
}

# Key(s) for encrypting stored secrets (common/crypto.py). Comma-separated, newest first.
FIELD_ENCRYPTION_KEY = env("FIELD_ENCRYPTION_KEY", default="")

# Password reset links work for 1 hour, and stop working once used (or after any sign-in).
PASSWORD_RESET_TIMEOUT = 60 * 60

# --- Continue with Google ----------------------------------------------------------------
# From Google Cloud Console → APIs & Services → Credentials → OAuth client (Web application).
# Authorised redirect URI: {PLATFORM_URL}/api/v1/accounts/google/callback
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", default="")
GOOGLE_CLIENT_SECRET = env("GOOGLE_CLIENT_SECRET", default="")

# --- Email --------------------------------------------------------------------------------
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Vendoloop <no-reply@vendoloop.com.au>")
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.smtp.EmailBackend")

# --- Links in emails ----------------------------------------------------------------------
# A wholesaler's site, e.g. https://northside.vendoloop.com.au
TENANT_URL_TEMPLATE = env("TENANT_URL_TEMPLATE", default="https://{slug}.vendoloop.com.au")
# Vendoloop's own site (also hosts the Continue with Google callback)
PLATFORM_URL = env("PLATFORM_URL", default="https://vendoloop.com.au")

# Where "new waitlist entry" alerts from the website go (the Vendoloop team). Empty = none.
WAITLIST_NOTIFY_EMAIL = env("WAITLIST_NOTIFY_EMAIL", default="")
