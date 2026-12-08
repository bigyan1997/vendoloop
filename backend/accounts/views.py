"""Account endpoints. Thin: check input, call a service, return the result."""

import re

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

from . import (
    audit,
    challenges,
    emails,
    google_auth,
    invitations,
    password_validation,
    passwords,
    selectors,
    services,
    sessions,
    two_factor,
    view_as,
)
from .bot_protection import is_honeypot_filled, verify_turnstile
from .models import Invitation, LoginSession
from .permissions import IsTenantAdmin, IsTenantOwner
from .selectors import current_membership, get_membership
from .serializers import (
    AcceptInvitationSerializer,
    ActivitySerializer,
    AddCustomerSerializer,
    AdminCustomerSerializer,
    BusinessSerializer,
    ChallengeSerializer,
    CodeSerializer,
    CustomerAdminSerializer,
    DisableTwoFactorSerializer,
    EmailOnlySerializer,
    InvitationSerializer,
    InviteContactSerializer,
    InviteStaffSerializer,
    LoginSerializer,
    OrderingHoldSerializer,
    PasswordChangeSerializer,
    ResetConfirmSerializer,
    SendResetSerializer,
    SignupSerializer,
    TokenSerializer,
    me_data,
)
from .throttling import (
    AdminResetUserThrottle,
    ApplyUserThrottle,
    GoogleIPThrottle,
    InviteIPThrottle,
    LoginEmailThrottle,
    LoginIPThrottle,
    PasswordChangeUserThrottle,
    PasswordCheckIPThrottle,
    RefreshIPThrottle,
    ResendEmailThrottle,
    ResendIPThrottle,
    ResetEmailThrottle,
    ResetIPThrottle,
    SignupEmailThrottle,
    SignupIPThrottle,
    TwoFactorIPThrottle,
    TwoFactorUserThrottle,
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
    user = services.check_password_login(request, **data)
    return _sign_in_or_challenge(request, user, method="password")


def _sign_in_or_challenge(request, user, *, method: str):
    """Sign in, unless the person has two-factor on: then ask for a code first."""
    if two_factor.is_enabled(user):
        challenge = challenges.create(
            user_id=user.pk, tenant_id=request.tenant.id if request.tenant else None, method=method
        )
        return Response({"two_factor_required": True, "challenge": challenge})
    device_id, new_device = _device_id(request)
    user, session = services.finish_login(request, user, device_id=device_id, method=method)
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
    return Response(me_data(request.user, current_membership(request), view_as.current(request)))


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

VISIBLE_STATUSES = selectors.VISIBLE_STATUSES


def _tenant_customers(request):
    # Only this wholesaler's cafés, and never ones still confirming their email.
    return selectors.customers_for_admin(request.tenant)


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


@api_view(["GET", "PATCH"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_detail_view(request, pk):
    """PATCH corrects details: business_name, abn, phone, street, suburb, state, postcode,
    reference_code, activity. Approval goes through approve/reject, never here."""
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    if request.method == "PATCH":
        serializer = AdminCustomerSerializer(
            data=request.data, partial=True, context={"tenant": request.tenant}
        )
        serializer.is_valid(raise_exception=True)
        services.update_customer_details(request, customer, serializer.validated_data)
        customer = _tenant_customers(request).get(pk=pk)  # fresh, with last sign-in
    return Response(CustomerAdminSerializer(customer).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_ordering_hold_view(request, pk):
    """{"paused": true, "note": "Overdue invoices"} puts ordering on hold; paused false resumes."""
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    serializer = OrderingHoldSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.set_ordering_hold(request, customer, **serializer.validated_data)
    return Response(CustomerAdminSerializer(_tenant_customers(request).get(pk=pk)).data)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
@throttle_classes([AdminResetUserThrottle])
def customer_send_reset_view(request, pk):
    """Email a password reset link to one of this customer's logins: {"email": ...}."""
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    serializer = SendResetSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    passwords.send_reset_for_customer_contact(request, customer, **serializer.validated_data)
    return Response({"detail": "Reset link sent. It works once and expires in 1 hour."})


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_view_as_view(request, pk):
    """Start viewing the ordering site as this customer. Returns the pass for X-View-As."""
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    token, session = view_as.start(request, customer)
    return Response(
        {
            "token": token,
            "expires_at": session.expires_at,
            "customer": {"id": customer.id, "business_name": customer.business_name},
        },
        status=status.HTTP_201_CREATED,
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def view_as_end_view(request):
    """Exit: ends the view-as pass sent in X-View-As (if any)."""
    view_as.end(request)
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def customer_invite_view(request, pk):
    """Invite another person to order for this café: {"email": ..., "full_name": ...}."""
    customer = get_object_or_404(_tenant_customers(request), pk=pk)
    serializer = InviteContactSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    invitation = invitations.invite_cafe_contact(request, customer, **serializer.validated_data)
    return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


# --- Café types (the wholesaler's own list) -----------------------------------------------------


def _activity_data(activity) -> dict:
    return {
        "id": activity.pk,
        "name": activity.name,
        "customer_count": getattr(activity, "customer_count", 0),
    }


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def activity_list_view(request):
    if request.method == "POST":
        serializer = ActivitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        activity = services.create_activity(request, request.tenant, **serializer.validated_data)
        return Response(_activity_data(activity), status=status.HTTP_201_CREATED)
    activities = selectors.activities_for_admin(request.tenant)
    return Response([_activity_data(a) for a in activities])


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def activity_detail_view(request, pk):
    activity = get_object_or_404(selectors.activities_for_admin(request.tenant), pk=pk)
    if request.method == "DELETE":
        services.delete_activity(request, activity)
        return Response(status=status.HTTP_204_NO_CONTENT)
    serializer = ActivitySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    services.rename_activity(request, activity, **serializer.validated_data)
    return Response(_activity_data(selectors.activities_for_admin(request.tenant).get(pk=pk)))


# --- Team (owners and staff) ------------------------------------------------------------------


@api_view(["GET"])
@permission_classes([IsAuthenticated, IsTenantAdmin])
def team_list_view(request):
    """Everyone who can use the admin. Staff can see it; only the owner can change it."""
    me = request.user.pk
    return Response(
        [
            {
                "id": m.pk,
                "full_name": m.user.full_name,
                "email": m.user.email,
                "role": m.role,
                "two_factor": two_factor.is_enabled(m.user),
                "is_you": m.user_id == me,
                "since": m.created_at,
            }
            for m in selectors.team_members(request.tenant)
        ]
    )


@api_view(["POST"])
@permission_classes([IsAuthenticated, IsTenantOwner])
def team_remove_view(request, pk):
    membership = get_object_or_404(selectors.team_members(request.tenant), pk=pk)
    services.remove_team_member(request, membership)
    return Response(status=status.HTTP_204_NO_CONTENT)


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
    return _sign_in_or_challenge(request, user, method="google")


# --- Invitations ------------------------------------------------------------------------------


def _add_customer(request):
    """The wholesaler adds a café directly (approved) and emails its contact an invite."""
    serializer = AddCustomerSerializer(data=request.data, context={"tenant": request.tenant})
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
    return _sign_in_or_challenge(request, user, method="invitation")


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


# --- Two-factor sign-in -----------------------------------------------------------------------


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([TwoFactorIPThrottle])
def login_two_factor_view(request):
    """Second step of signing in: {challenge, code} (app code or backup code)."""
    _require_app_header(request)
    serializer = ChallengeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    challenge, code = serializer.validated_data["challenge"], serializer.validated_data["code"]
    data = challenges.peek(challenge, request.tenant.id if request.tenant else None)
    user = services.User.objects.filter(pk=data["user_id"], is_active=True).first()
    if user is None:
        raise challenges.ChallengeInvalid()
    try:
        kind = two_factor.verify(user, code)
    except two_factor.TwoFactorError:
        challenges.record_failure(challenge, data)
        audit.record("login.two_factor_failed", tenant=request.tenant, actor=user, request=request)
        raise
    if not challenges.use_up(challenge):
        raise challenges.ChallengeInvalid()
    if kind == "backup":
        emails.security_alert(user, "A backup code was used to sign in", audit.client_ip(request))
    device_id, new_device = _device_id(request)
    user, session = services.finish_login(
        request, user, device_id=device_id, method=f"{data['method']}+2fa"
    )
    return _login_response(request, user, session, new_device, device_id)


@api_view(["GET"])
def two_factor_status_view(request):
    return Response(
        {
            "enabled": two_factor.is_enabled(request.user),
            "required": two_factor.is_required(request.user),
            "backup_codes_left": two_factor.backup_codes_left(request.user),
        }
    )


@api_view(["POST"])
@throttle_classes([TwoFactorUserThrottle])
def two_factor_setup_view(request):
    """Step 1: a new secret. The page shows it as a QR code (otpauth_uri) and as text."""
    _require_app_header(request)
    secret, uri = two_factor.start_setup(request.user)
    return Response(
        {"secret": secret, "otpauth_uri": uri, "qr_code": two_factor.qr_code_data_uri(uri)}
    )


@api_view(["POST"])
@throttle_classes([TwoFactorUserThrottle])
def two_factor_confirm_view(request):
    """Step 2: the first code from the app. Returns backup codes, shown once."""
    _require_app_header(request)
    serializer = CodeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    codes = two_factor.confirm_setup(request.user, serializer.validated_data["code"])
    audit.record("two_factor.enabled", tenant=request.tenant, actor=request.user, request=request)
    emails.security_alert(
        request.user, "Two-factor sign-in was turned on", audit.client_ip(request)
    )
    return Response({"backup_codes": codes})


@api_view(["POST"])
@throttle_classes([TwoFactorUserThrottle])
def two_factor_backup_codes_view(request):
    """New backup codes (the old ones stop working). Needs a current app code."""
    _require_app_header(request)
    serializer = CodeSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    two_factor.verify(request.user, serializer.validated_data["code"])
    codes = two_factor.new_backup_codes(request.user)
    audit.record(
        "two_factor.backup_codes_replaced",
        tenant=request.tenant,
        actor=request.user,
        request=request,
    )
    emails.security_alert(request.user, "New backup codes were created", audit.client_ip(request))
    return Response({"backup_codes": codes})


@api_view(["POST"])
@throttle_classes([TwoFactorUserThrottle])
def two_factor_disable_view(request):
    """Cafés only (it's required for admins). Needs a code, and the password if they have one."""
    _require_app_header(request)
    serializer = DisableTwoFactorSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    user = request.user
    if user.has_usable_password() and not user.check_password(
        serializer.validated_data.get("password", "")
    ):
        raise passwords.WrongCurrentPassword()
    two_factor.verify(user, serializer.validated_data["code"])
    two_factor.disable(user)
    audit.record("two_factor.disabled", tenant=request.tenant, actor=user, request=request)
    emails.security_alert(user, "Two-factor sign-in was turned off", audit.client_ip(request))
    return Response(status=status.HTTP_204_NO_CONTENT)


# --- Signed-in devices --------------------------------------------------------------------------


def _session_data(session: LoginSession, current_sid) -> dict:
    return {
        "id": session.id,
        "site": session.tenant.name if session.tenant else "Vendoloop",
        "device": session.user_agent or "Unknown device",
        "ip_address": session.ip_address,
        "signed_in_at": session.created_at,
        "last_active_at": session.last_used_at,
        "this_device": session.id == current_sid,
    }


@api_view(["GET"])
def session_list_view(request):
    current_sid = request.auth.get("sid") if request.auth else None
    active = LoginSession.objects.filter(user=request.user, revoked_at=None).select_related(
        "tenant"
    )
    return Response([_session_data(s, current_sid) for s in active])


@api_view(["POST"])
def session_revoke_view(request, pk):
    _require_app_header(request)
    session = get_object_or_404(LoginSession, pk=pk, user=request.user, revoked_at=None)
    sessions.revoke_session(session)
    audit.record(
        "session.revoked",
        tenant=request.tenant,
        actor=request.user,
        target=session,
        request=request,
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["POST"])
def session_revoke_others_view(request):
    _require_app_header(request)
    current_sid = request.auth.get("sid") if request.auth else None
    for session in LoginSession.objects.filter(user=request.user, revoked_at=None).exclude(
        pk=current_sid
    ):
        sessions.revoke_session(session)
    audit.record(
        "session.revoked_others", tenant=request.tenant, actor=request.user, request=request
    )
    return Response(status=status.HTTP_204_NO_CONTENT)


# --- Live leaked-password check (while someone types a new password) -----------------------

HASH_PREFIX = re.compile(r"^[0-9A-Fa-f]{5}$")


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([PasswordCheckIPThrottle])
def password_check_view(request, prefix):
    """The browser hashes the password (SHA-1) and sends only the first 5 characters; we
    return every leaked hash starting with them and the browser looks for the rest itself.
    The password, and even its full hash, never reach us. Same data as the check that runs
    when the password is saved (accounts/password_validation.py)."""
    _require_app_header(request)
    if not HASH_PREFIX.match(prefix):
        raise ValidationError({"prefix": "Five hex characters."})
    found = password_validation.breached_suffixes(prefix)
    if found is None:
        return Response({"available": False, "suffixes": []})
    return Response({"available": True, "suffixes": sorted(found)})
