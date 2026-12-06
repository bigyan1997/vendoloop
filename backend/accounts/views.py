"""Account endpoints. Thin: check input, call a service, return the result."""

from django.conf import settings
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from . import services, sessions
from .selectors import current_membership, get_membership
from .serializers import LoginSerializer, me_data
from .throttling import LoginEmailThrottle, LoginIPThrottle, RefreshIPThrottle

# Cookie-based endpoints must be called by our own JavaScript, which always sends this
# header. A plain cross-site form or link can't add it, which blocks CSRF-style tricks.
REQUIRED_HEADER = "HTTP_X_REQUESTED_WITH"


def _require_app_header(request):
    if request.META.get(REQUIRED_HEADER) != "XMLHttpRequest":
        raise PermissionDenied("Missing X-Requested-With header.")


def _set_refresh_cookie(response, refresh: str):
    c = settings.REFRESH_COOKIE
    response.set_cookie(
        c["name"],
        refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=c["path"],
        secure=c["secure"],
        httponly=True,
        samesite=c["samesite"],
    )


def _clear_refresh_cookie(response):
    c = settings.REFRESH_COOKIE
    response.delete_cookie(c["name"], path=c["path"], samesite=c["samesite"])


def _device_id(request) -> tuple[str, bool]:
    """The browser's long-lived random device id, and whether it's new."""
    existing = request.COOKIES.get(settings.DEVICE_COOKIE["name"])
    if existing and 20 <= len(existing) <= 100:
        return existing, False
    return sessions.new_device_id(), True


def _set_device_cookie(response, device_id: str):
    c = settings.DEVICE_COOKIE
    response.set_cookie(
        c["name"],
        device_id,
        max_age=c["max_age"],
        path=c["path"],
        secure=c["secure"],
        httponly=True,
        samesite=c["samesite"],
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([LoginIPThrottle, LoginEmailThrottle])
def login_view(request):
    _require_app_header(request)
    serializer = LoginSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    device_id, new_device = _device_id(request)
    user, session = services.log_in(request, device_id=device_id, **serializer.validated_data)
    access, refresh = sessions.issue_tokens(user, request.tenant, session)

    response = Response({"access": access, **me_data(user, get_membership(user, request.tenant))})
    _set_refresh_cookie(response, refresh)
    if new_device:
        _set_device_cookie(response, device_id)
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([RefreshIPThrottle])
def refresh_view(request):
    _require_app_header(request)
    raw = request.COOKIES.get(settings.REFRESH_COOKIE["name"])
    try:
        _user, access, refresh = sessions.rotate(raw, request.tenant)
    except sessions.SessionInvalid as error:
        response = Response({"detail": error.message, "code": error.code}, status=401)
        _clear_refresh_cookie(response)
        return response
    response = Response({"access": access})
    _set_refresh_cookie(response, refresh)
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
def logout_view(request):
    _require_app_header(request)
    sessions.end_session(request.COOKIES.get(settings.REFRESH_COOKIE["name"]))
    response = Response(status=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response


@api_view(["GET"])
def me_view(request):
    return Response(me_data(request.user, current_membership(request)))
