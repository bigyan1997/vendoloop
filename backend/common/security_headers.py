"""Security headers Django's own SecurityMiddleware doesn't set.

Django already sends HSTS, X-Content-Type-Options, Referrer-Policy, Cross-Origin-Opener-Policy
and X-Frame-Options (see settings). This adds:

- Content-Security-Policy: what a browser may load. API answers are JSON and never need to load
  anything, so they get "nothing at all". HTML pages Django renders (Django admin, the dev-only
  browsable API) may load only files from this site.
- Permissions-Policy: switch off browser features (camera, microphone, ...) we never use.
- Cross-Origin-Resource-Policy: other sites can't embed our responses.
- Cache-Control: no-store on the API, so private data (prices, orders, sessions) isn't kept by
  browsers or shared caches.

The React app is served by Vercel, not Django; its headers live in frontend/vercel.json.
"""

API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
HTML_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; object-src 'none'; "
    "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
PERMISSIONS_POLICY = (
    "accelerometer=(), camera=(), display-capture=(), geolocation=(), gyroscope=(), "
    "magnetometer=(), microphone=(), payment=(), usb=()"
)


class SecurityHeadersMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        is_html = response.get("Content-Type", "").startswith("text/html")
        response.setdefault("Content-Security-Policy", HTML_CSP if is_html else API_CSP)
        response.setdefault("Permissions-Policy", PERMISSIONS_POLICY)
        response.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
        return response
