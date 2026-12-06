"""Checks the access token on every API request.

On top of SimpleJWT's checks (signature, expiry, active user) it makes sure:
- the token was issued for *this* site (wholesaler), and
- the user hasn't been signed out everywhere since (token_version).
"""

from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.authentication import JWTAuthentication


class TenantJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            return None
        user, token = result
        tenant = getattr(request, "tenant", None)
        if token.get("tenant_id") != (tenant.id if tenant else None):
            raise AuthenticationFailed("This sign-in is for a different site.", code="wrong_site")
        if token.get("ver") != user.token_version:
            raise AuthenticationFailed("Please sign in again.", code="session_revoked")
        return user, token
