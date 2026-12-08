import json

from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpRequest

from .models import AuditEvent


def client_ip(request: HttpRequest | None) -> str | None:
    """The caller's IP. TODO(deploy): trust X-Forwarded-For only from our proxy (Railway)."""
    if request is None:
        return None
    return request.META.get("REMOTE_ADDR")


def record(action: str, *, tenant=None, actor=None, target=None, request=None, **data):
    """Write one audit entry, e.g. record("customer.approved", tenant=t, actor=u, target=c).
    Money, dates and times in `data` are stored as text (JSON has no type for them)."""
    data = json.loads(json.dumps(data, cls=DjangoJSONEncoder))
    return AuditEvent.objects.create(
        tenant=tenant,
        actor=actor if actor is not None and actor.is_authenticated else None,
        action=action,
        target_type=type(target).__name__ if target is not None else "",
        target_id=str(target.pk) if target is not None else "",
        ip_address=client_ip(request),
        data=data,
    )
