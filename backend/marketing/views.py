from rest_framework import status
from rest_framework.decorators import api_view, permission_classes, throttle_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts import audit
from accounts.bot_protection import is_honeypot_filled, verify_turnstile

from . import services
from .serializers import WaitlistSerializer
from .throttling import WaitlistEmailThrottle, WaitlistIPThrottle

THANKS = {
    "detail": "Thanks! We've emailed you a copy and we'll be in touch to set up your account."
}


@api_view(["POST"])
@permission_classes([AllowAny])
@throttle_classes([WaitlistIPThrottle, WaitlistEmailThrottle])
def waitlist_view(request):
    """Public form on Vendoloop's own site. The same answer whether the email is new or
    already on the list, so the form can't be used to find out who has signed up."""
    # Another website can't add this header to a cross-site request.
    if request.META.get("HTTP_X_REQUESTED_WITH") != "XMLHttpRequest":
        raise PermissionDenied("Missing X-Requested-With header.")
    if request.tenant is not None:
        raise NotFound("This form is on Vendoloop's own site.")
    if is_honeypot_filled(request.data):
        return Response(THANKS, status=status.HTTP_202_ACCEPTED)  # bot: quietly drop it
    serializer = WaitlistSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    verify_turnstile(request.data.get("turnstile_token"), audit.client_ip(request))
    services.join_waitlist(**serializer.validated_data)
    return Response(THANKS, status=status.HTTP_202_ACCEPTED)
