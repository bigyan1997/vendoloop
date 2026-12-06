"""Continue with Google (OpenID Connect, authorization-code flow with PKCE).

Google only allows sign-in from addresses registered in advance, and it doesn't accept
wildcards like *.vendoloop.com.au. So every wholesaler's site sends people through one
central address (PLATFORM_URL) and back:

  northside.vendoloop.com.au  "Continue with Google"
    → vendoloop.com.au/api/v1/accounts/google/start?tenant=northside
    → Google (person picks their account)
    → vendoloop.com.au/api/v1/accounts/google/callback  (we check everything)
    → northside.vendoloop.com.au/auth/google#code=<one-time code, 60 seconds>
    → the page posts the code to /api/v1/accounts/google/complete and is signed in.

Protections:
- state: random, stored server-side and in a cookie on the central site. The callback must
  match both, which stops someone tricking a browser into finishing *their* sign-in.
- PKCE: the code Google returns is useless without a secret only our server holds.
- nonce: ties Google's identity token to this exact sign-in attempt.
- The identity token's signature, audience, issuer and expiry are checked with Google's
  own library; the email must be verified by Google.
- We only ever send people back to a real, active wholesaler's site (no open redirect).
- The hand-off code works once, for 60 seconds, and only on the site it was made for.
"""

import base64
import hashlib
import json
import secrets
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache
from google.auth.transport import Request as GoogleRequest
from google.auth.transport import Response as GoogleResponse
from google.oauth2 import id_token as google_id_token

from common.errors import DomainError

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
# Safe: a URL.
TOKEN_URL = "https://oauth2.googleapis.com/token"  # nosec B105
STATE_TTL = 10 * 60
HANDOFF_TTL = 60


class GoogleSignInFailed(DomainError):
    code = "google_sign_in_failed"
    default_message = "Google sign-in didn't work. Please try again."


class GoogleNotConfigured(DomainError):
    status_code = 503
    code = "google_not_configured"
    default_message = "Continue with Google isn't available yet."


def is_configured() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def callback_url() -> str:
    return settings.PLATFORM_URL + "/api/v1/accounts/google/callback"


def _key(kind: str, value: str) -> str:
    # Store only a hash of the secret value as the cache key.
    return f"google:{kind}:{hashlib.sha256(value.encode()).hexdigest()}"


def _take_once(key: str):
    """Read a cache entry and delete it; only the caller that deletes it gets the value."""
    value = cache.get(key)
    if value is None or not cache.delete(key):
        return None
    return value


# --- 1. Start ---------------------------------------------------------------------------------


def start(tenant_id: int) -> tuple[str, str]:
    """Returns (url to send the browser to at Google, state for the cookie)."""
    if not is_configured():
        raise GoogleNotConfigured()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=")
    cache.set(
        _key("state", state),
        {"tenant_id": tenant_id, "nonce": nonce, "verifier": verifier},
        STATE_TTL,
    )
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": callback_url(),
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge.decode(),
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTHORIZE_URL}?{urllib.parse.urlencode(params)}", state


# --- 2. Callback ------------------------------------------------------------------------------


def take_state(state: str | None, cookie_state: str | None) -> dict:
    if not state or not cookie_state or not secrets.compare_digest(state, cookie_state):
        raise GoogleSignInFailed()
    data = _take_once(_key("state", state))
    if data is None:
        raise GoogleSignInFailed()
    return data


def exchange_code(code: str, verifier: str) -> str:
    """Swap Google's one-time code for an identity token (server to server)."""
    body = urllib.parse.urlencode(
        {
            "code": code,
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "redirect_uri": callback_url(),
            "grant_type": "authorization_code",
            "code_verifier": verifier,
        }
    ).encode()
    request = urllib.request.Request(TOKEN_URL, data=body, method="POST")
    try:
        # Safe: fixed https URL.
        with urllib.request.urlopen(request, timeout=10) as response:  # nosec B310
            payload = json.load(response)
    except (OSError, ValueError) as error:
        raise GoogleSignInFailed() from error
    token = payload.get("id_token")
    if not token:
        raise GoogleSignInFailed()
    return token


class _UrllibResponse(GoogleResponse):
    def __init__(self, status, headers, data):
        self._status, self._headers, self._data = status, headers, data

    @property
    def status(self):
        return self._status

    @property
    def headers(self):
        return self._headers

    @property
    def data(self):
        return self._data


class UrllibTransport(GoogleRequest):
    """Lets google-auth fetch Google's public signing keys using Python's built-in urllib,
    so we don't need the extra `requests` library."""

    def __call__(self, url, method="GET", body=None, headers=None, timeout=10, **kwargs):
        # google-auth only ever asks for Google's https URLs; refuse anything else (file:, http:).
        if not url.startswith("https://"):
            raise ValueError("Only https URLs are allowed.")
        request = urllib.request.Request(url, data=body, headers=headers or {}, method=method)
        try:
            # Safe: https checked above.
            with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310
                return _UrllibResponse(response.status, dict(response.headers), response.read())
        except urllib.error.HTTPError as error:
            return _UrllibResponse(error.code, dict(error.headers), error.read())


def verify_id_token(token: str) -> dict:
    """Signature, audience (our client id), issuer and expiry, checked by Google's library."""
    try:
        return google_id_token.verify_oauth2_token(
            token, UrllibTransport(), audience=settings.GOOGLE_CLIENT_ID
        )
    except ValueError as error:
        raise GoogleSignInFailed() from error


def checked_claims(code: str, state_data: dict) -> dict:
    claims = verify_id_token(exchange_code(code, state_data["verifier"]))
    if not secrets.compare_digest(str(claims.get("nonce", "")), state_data["nonce"]):
        raise GoogleSignInFailed()
    if claims.get("email_verified") is not True or not claims.get("email") or not claims.get("sub"):
        raise GoogleSignInFailed("Your Google account's email isn't verified.")
    return claims


# --- 3. Hand-off to the wholesaler's site ------------------------------------------------------


def make_handoff_code(user_id: int, tenant_id: int) -> str:
    code = secrets.token_urlsafe(32)
    cache.set(_key("handoff", code), {"user_id": user_id, "tenant_id": tenant_id}, HANDOFF_TTL)
    return code


def take_handoff_code(code: str, tenant_id: int | None) -> int:
    data = _take_once(_key("handoff", code or ""))
    if data is None or data["tenant_id"] != tenant_id:
        raise GoogleSignInFailed("This sign-in link has expired. Please try again.")
    return data["user_id"]
