"""Account endpoints. Thin: check input, call a service, return the result."""

from django.conf import settings
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from . import audit, services, sessions
from .bot_protection import is_honeypot_filled, verify_turnstile
from .models import Customer
from .permissions import IsTenantAdmin
from .selectors import current_membership, get_membership
from .serializers import (
    BusinessSerializer,
    CustomerAdminSerializer,
    EmailOnlySerializer,
    LoginSerializer,
    SignupSerializer,
    TokenSerializer,
    me_data,
)
from .throttling import (
    ApplyUserThrottle,
    LoginEmailThrottle,
    LoginIPThrottle,
    RefreshIPThrottle,
    ResendEmailThrottle,
    ResendIPThrottle,
    SignupEmailThrottle,
    SignupIPThrottle,
)

CHECK_EMAIL = {"detail": "Thanks! Check your email for the next step."}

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
    data = serializer.validated_data
    verify_turnstile(data.pop("turnstile_token"), audit.client_ip(request))
    device_id, new_device = _device_id(request)
    user, session = services.log_in(request, device_id=device_id, **data)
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


# --- Café signup and email confirmation --------------------------------------------------------


def _require_tenant_site(request):
    if request.tenant is None:
        raise NotFound("Sign up on the wholesaler's own site.")


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([SignupIPThrottle, SignupEmailThrottle])
def signup_view(request):
    _require_app_header(request)
    _require_tenant_site(request)
    if is_honeypot_filled(request.data):
        return Response(CHECK_EMAIL, status=status.HTTP_202_ACCEPTED)  # bot: quietly drop it
    serializer = SignupSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    verify_turnstile(request.data.get("turnstile_token"), audit.client_ip(request))
    services.sign_up(request, **serializer.validated_data)
    return Response(CHECK_EMAIL, status=status.HTTP_202_ACCEPTED)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ResendIPThrottle, ResendEmailThrottle])
def resend_verification_view(request):
    _require_app_header(request)
    _require_tenant_site(request)
    serializer = EmailOnlySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    verify_turnstile(request.data.get("turnstile_token"), audit.client_ip(request))
    services.resend_verification(request, **serializer.validated_data)
    return Response(CHECK_EMAIL, status=status.HTTP_202_ACCEPTED)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ResendIPThrottle])
def verify_email_view(request):
    _require_app_header(request)
    serializer = TokenSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.confirm_email(request, **serializer.validated_data)
    return Response({"detail": "Email confirmed. You can sign in now."})


@api_view(["POST"])
@permission_classes([IsAuthenticated])
@throttle_classes([ApplyUserThrottle])
def apply_view(request):
    """A signed-in person with no account here yet applies (e.g. after Continue with Google)."""
    _require_tenant_site(request)
    serializer = BusinessSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    customer = services.apply_as_existing_user(request, **serializer.validated_data)
    return Response(
        {"detail": "Application sent.", "status": customer.status}, status=status.HTTP_201_CREATED
    )


# --- Approval queue (wholesaler owners and staff) ----------------------------------------------

VISIBLE_STATUSES = [Customer.Status.PENDING, Customer.Status.APPROVED, Customer.Status.REJECTED]


def _tenant_customers(request):
    # Only this wholesaler's cafés, and never ones still confirming their email.
    return (
        Customer.objects.for_tenant(request.tenant)
        .filter(status__in=VISIBLE_STATUSES)
        .select_related("decided_by")
        .prefetch_related("memberships__user")
    )


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_list_view(request):
    customers = _tenant_customers(request)
    status_filter = request.query_params.get("status")
    if status_filter:
        if status_filter not in VISIBLE_STATUSES:
            return Response({"detail": "Unknown status."}, status=400)
        customers = customers.filter(status=status_filter)
    # TODO(phase1): pagination once lists get long.
    return Response(CustomerAdminSerializer(customers, many=True).data)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_detail_view(request, pk):
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    return Response(CustomerAdminSerializer(customer).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_approve_view(request, pk):
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    customer = services.approve_customer(request, customer)
    return Response(CustomerAdminSerializer(customer).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_reject_view(request, pk):
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    customer = services.reject_customer(request, customer)
    return Response(CustomerAdminSerializer(customer).data)
