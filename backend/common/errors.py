"""Domain errors: business rules that were broken (cutoff passed, plan limit reached...).

Services raise these. The DRF exception handler below turns them into a JSON error
with a clear message, so views don't need try/except for every rule.
"""

from rest_framework.response import Response
from rest_framework.views import exception_handler


class DomainError(Exception):
    status_code = 400
    code = "domain_error"
    default_message = "This action isn't allowed."

    def __init__(self, message: str | None = None):
        self.message = message or self.default_message
        super().__init__(self.message)


class PlanLimitReached(DomainError):
    status_code = 403
    code = "plan_limit_reached"
    default_message = "You've reached the limit on your plan. Upgrade to add more."


class FeatureNotAvailable(DomainError):
    status_code = 403
    code = "feature_not_available"
    default_message = "This feature isn't included in your plan. Upgrade to use it."


def api_exception_handler(exc, context):
    if isinstance(exc, DomainError):
        return Response({"detail": exc.message, "code": exc.code}, status=exc.status_code)
    return exception_handler(exc, context)
