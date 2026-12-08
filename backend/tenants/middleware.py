"""Works out which wholesaler a request is for, from the address it was sent to."""

from django.conf import settings
from django.http import Http404
from django.http.request import split_domain_port

from .selectors import get_active_tenant_by_slug


def tenant_slug_from_host(host: str, platform_domain: str) -> str | None:
    """'acme.vendoloop.com.au' -> 'acme'. The platform domain itself (with or without
    'www.'), or any other host, gives None. Raises Http404 for nested subdomains like
    'a.b.vendoloop.com.au'."""
    domain, _port = split_domain_port(host)
    domain = domain.lower()
    suffix = "." + platform_domain.lower()
    if not domain.endswith(suffix):
        return None
    slug = domain[: -len(suffix)]
    if "." in slug:
        raise Http404("No wholesaler at this address.")
    if slug == "www":  # www.vendoloop.com.au is Vendoloop's own site ("www" is reserved)
        return None
    return slug


class TenantMiddleware:
    """Sets request.tenant.

    - {slug}.PLATFORM_DOMAIN  -> that wholesaler (404 if unknown or inactive)
    - PLATFORM_DOMAIN itself  -> None (Vendoloop's own marketing site)
    - anything else           -> None
    """

    # TODO(phase3): look up verified custom domains (Domain model) for "anything else".
    # TODO(phase1): in production, read the original host from X-Forwarded-Host
    #   (USE_X_FORWARDED_HOST) once the Vercel rewrite is set up.

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.tenant = None
        slug = tenant_slug_from_host(request.get_host(), settings.PLATFORM_DOMAIN)
        if slug is not None:
            request.tenant = get_active_tenant_by_slug(slug)
            if request.tenant is None:
                raise Http404("No wholesaler at this address.")
        return self.get_response(request)
