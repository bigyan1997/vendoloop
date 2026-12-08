from django.conf import settings
from django.core.checks import Error, register


@register("security")
def rate_limits_on(app_configs=None, **kwargs):
    """The live site must never run without rate limits (they slow down password guessing
    and form spam). Only local development may switch them off."""
    if settings.DEBUG or getattr(settings, "RATE_LIMITS_ENABLED", True):
        return []
    return [
        Error(
            "Rate limits are switched off outside development.",
            hint="Set RATE_LIMITS_ENABLED = True (config/settings/prod.py does this).",
            id="common.E001",
        )
    ]


@register("security")
def redis_set_in_production(app_configs=None, **kwargs):
    """Without Redis the live site has no background jobs (standing orders, locking at
    cutoff) and keeps its cache in the database."""
    if settings.DEBUG or getattr(settings, "REDIS_URL", "") or _testing():
        return []
    return [
        Error(
            "REDIS_URL isn't set.",
            hint="Production needs Redis for background jobs and the cache.",
            id="common.E002",
        )
    ]


def _testing() -> bool:
    return settings.CELERY_BROKER_URL == "memory://" and getattr(
        settings, "CELERY_TASK_ALWAYS_EAGER", False
    )
