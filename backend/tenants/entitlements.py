"""The only place that reads what a plan allows. Use these functions, never plan.limits directly.

Business rule: orders are never limited, and nothing is deleted when a plan changes.
Limits only block *adding* more.
"""

from common.errors import FeatureNotAvailable, PlanLimitReached

from .models import Tenant


def has_feature(tenant: Tenant, key: str) -> bool:
    """True only if the plan explicitly switches the feature on."""
    return tenant.plan.features.get(key) is True


def within_limit(tenant: Tenant, key: str, count: int) -> bool:
    """Is `count` allowed for this limit? Pass the total you'd have *after* adding.

    A limit of null means unlimited. A key the plan doesn't define is a programming
    error (usually a typo), so it raises instead of quietly allowing anything.
    """
    if key not in tenant.plan.limits:
        raise KeyError(f"Plan '{tenant.plan.code}' has no limit called '{key}'.")
    limit = tenant.plan.limits[key]
    return limit is None or count <= limit


def require_feature(tenant: Tenant, key: str) -> None:
    """For services: stop with a 403 'upgrade' message if the feature is off."""
    if not has_feature(tenant, key):
        raise FeatureNotAvailable()


def require_within_limit(tenant: Tenant, key: str, count: int) -> None:
    """For services: stop with a 403 'upgrade' message if adding would go over the limit."""
    if not within_limit(tenant, key, count):
        raise PlanLimitReached()
