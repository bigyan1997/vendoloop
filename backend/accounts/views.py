"""Account endpoints. Thin: check input, call a service, return the result."""

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from tenants.models import Tenant
from tenants.selectors import get_active_tenant_by_slug, tenant_url

from . import audit, google_auth, invitations, passwords, services, sessions
from .bot_protection import is_honeypot_filled, verify_turnstile
from .models import Customer, Invitation
from .permissions import IsTenantAdmin, IsTenantOwner
from .selectors import current_membership, get_membership
from .serializers import (
    AcceptInvitationSerializer,
    AddCustomerSerializer,
    BusinessSerializer,
    CustomerAdminSerializer,
    EmailOnlySerializer,
    InvitationSerializer,
    InviteStaffSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    ResetConfirmSerializer,
    SignupSerializer,
    TokenSerializer,
    me_data,
)
from .throttling import (
    ApplyUserThrottle,
    GoogleIPThrottle,
    InviteIPThrottle,
    LoginEmailThrottle,
    LoginIPThrottle,
    PasswordChangeUserThrottle,
    RefreshIPThrottle,
    ResendEmailThrottle,
    ResendIPThrottle,
    ResetEmailThrottle,
    ResetIPThrottle,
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
    return _login_response(request, user, session, new_device, device_id)


def _login_response(request, user, session, new_device, device_id):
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


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_list_view(request):
    if request.method == "POST":
        return _add_customer(request)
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


# --- Continue with Google (see google_auth.py for the whole flow) -------------------------------

GOOGLE_STATE_COOKIE = "vl_google_state"
GOOGLE_COOKIE_PATH = "/api/v1/accounts/google/"


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([GoogleIPThrottle])
def google_start_view(request):
    """On Vendoloop's own address. ?tenant=<slug>&ts=<Turnstile token>"""
    if request.tenant is not None:
        raise NotFound("Start Google sign-in from the central address.")
    tenant = get_active_tenant_by_slug(str(request.query_params.get("tenant", "")))
    if tenant is None:
        raise NotFound("No wholesaler at this address.")
    try:
        verify_turnstile(request.query_params.get("ts"), audit.client_ip(request))
        url, state = google_auth.start(tenant.id)
    except services.DomainError as error:
        return HttpResponseRedirect(tenant_url(tenant, f"/login#google_error={error.code}"))
    response = HttpResponseRedirect(url)
    response.set_cookie(
        GOOGLE_STATE_COOKIE,
        state,
        max_age=google_auth.STATE_TTL,
        path=GOOGLE_COOKIE_PATH,
        secure=settings.REFRESH_COOKIE["secure"],
        httponly=True,
        samesite="Lax",  # must survive the top-level redirect back from Google
    )
    return response


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([GoogleIPThrottle])
def google_callback_view(request):
    """Google sends the browser here. Always ends with a redirect to a wholesaler's site
    (or Vendoloop's own site if we can't tell which one), never to anywhere else."""
    tenant = None
    try:
        state_data = google_auth.take_state(
            request.query_params.get("state"), request.COOKIES.get(GOOGLE_STATE_COOKIE)
        )
        tenant = Tenant.objects.filter(pk=state_data["tenant_id"], is_active=True).first()
        if tenant is None or request.query_params.get("error"):
            raise google_auth.GoogleSignInFailed()
        claims = google_auth.checked_claims(request.query_params.get("code", ""), state_data)
        request.tenant = tenant  # for the audit log
        user = services.user_from_google(request, claims)
        code = google_auth.make_handoff_code(user.id, tenant.id)
        target = tenant_url(tenant, f"/auth/google#code={code}")
    except services.DomainError as error:
        base = tenant_url(tenant, "/login") if tenant else settings.PLATFORM_URL + "/"
        target = f"{base}#google_error={error.code}"
    response = HttpResponseRedirect(target)
    response.delete_cookie(GOOGLE_STATE_COOKIE, path=GOOGLE_COOKIE_PATH)
    return response


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([GoogleIPThrottle])
def google_complete_view(request):
    """On the wholesaler's site: swap the one-time code for a normal sign-in."""
    _require_app_header(request)
    _require_tenant_site(request)
    serializer = TokenSerializer(data={"token": request.data.get("code", "")})
    serializer.is_valid(raise_exception=True)
    user_id = google_auth.take_handoff_code(serializer.validated_data["token"], request.tenant.id)
    user = services.User.objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        raise services.AccountDisabled()
    device_id, new_device = _device_id(request)
    user, session = services.finish_login(request, user, device_id=device_id, method="google")
    return _login_response(request, user, session, new_device, device_id)


# --- Invitations ------------------------------------------------------------------------------


def _add_customer(request):
    """The wholesaler adds a café directly (approved) and emails its contact an invite."""
    serializer = AddCustomerSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    customer = invitations.add_customer_and_invite(request, **serializer.validated_data)
    return Response(CustomerAdminSerializer(customer).data, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantOwner])
def invite_staff_view(request):
    serializer = InviteStaffSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    invitation = invitations.invite_staff(request, **serializer.validated_data)
    return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def invitation_list_view(request):
    open_ones = invitations.open_invitations(request.tenant).select_related(
        "customer", "invited_by"
    )
    return Response(InvitationSerializer(open_ones, many=True).data)


def _tenant_invitation(request, pk) -> Invitation:
    return get_object_or_404(Invitation.objects.for_tenant(request.tenant), pk=pk)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def invitation_resend_view(request, pk):
    invitation = invitations.resend(request, _tenant_invitation(request, pk))
    return Response(InvitationSerializer(invitation).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def invitation_revoke_view(request, pk):
    invitations.revoke(request, _tenant_invitation(request, pk))
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([InviteIPThrottle])
def invitation_lookup_view(request):
    """For the accept page: who the invite is for, so it can show the right form.
    POST (not GET) so the token never appears in a URL or server log."""
    _require_app_header(request)
    _require_tenant_site(request)
    invitation = invitations.find_open(request.tenant, str(request.data.get("token", "")))
    return Response(
        {
            "email": invitation.email,
            "full_name": invitation.full_name,
            "role": invitation.role,
            "wholesaler": invitation.tenant.name,
            "business_name": invitation.customer.business_name if invitation.customer else None,
            "has_login": services.User.objects.filter(email=invitation.email).exists(),
        }
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([InviteIPThrottle])
def invitation_accept_view(request):
    """Accept, and sign straight in."""
    _require_app_header(request)
    _require_tenant_site(request)
    serializer = AcceptInvitationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        user = invitations.accept(request, **serializer.validated_data)
    except DjangoValidationError as error:
        raise ValidationError({"password": error.messages}) from error
    device_id, new_device = _device_id(request)
    user, session = services.finish_login(request, user, device_id=device_id, method="invitation")
    return _login_response(request, user, session, new_device, device_id)


# --- Passwords --------------------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ResetIPThrottle, ResetEmailThrottle])
def password_reset_view(request):
    _require_app_header(request)
    serializer = EmailOnlySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    verify_turnstile(request.data.get("turnstile_token"), audit.client_ip(request))
    passwords.request_reset(request, **serializer.validated_data)
    return Response(
        {"detail": "If that email has a login, we've sent a link to reset the password."},
        status=status.HTTP_202_ACCEPTED,
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([ResetIPThrottle])
def password_reset_confirm_view(request):
    _require_app_header(request)
    serializer = ResetConfirmSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        passwords.confirm_reset(request, **serializer.validated_data)
    except DjangoValidationError as error:
        raise ValidationError({"new_password": error.messages}) from error
    return Response({"detail": "Password changed. Sign in with your new password."})


@api_view(["POST"])
@throttle_classes([PasswordChangeUserThrottle])
def password_change_view(request):
    """Signed in: change password. Every other device is signed out; this one stays in."""
    _require_app_header(request)
    serializer = PasswordChangeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    try:
        user = passwords.change(request, **serializer.validated_data)
    except DjangoValidationError as error:
        raise ValidationError({"new_password": error.messages}) from error
    device_id, new_device = _device_id(request)
    session = sessions.start_session(
        user,
        request.tenant,
        device_id=device_id,
        user_agent=request.META.get("HTTP_USER_AGENT", ""),
        ip=audit.client_ip(request),
    )
    return _login_response(request, user, session, new_device, device_id)
