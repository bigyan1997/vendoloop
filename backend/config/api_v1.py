"""Every v1 API route is listed here, so nothing can sit outside /api/v1/ by accident.

To add a module: path("<module>/", include("<module>.urls")).
When we need a breaking change, copy this file to api_v2.py and mount it at /api/v2/;
v1 keeps working for older clients.
"""

from django.urls import include, path

urlpatterns = [
    path("", include("common.urls")),  # /api/v1/health
    path("", include("tenants.urls")),  # /api/v1/tenant-config
    path("accounts/", include("accounts.urls")),  # /api/v1/accounts/...
    path("catalog/", include("catalog.urls")),  # /api/v1/catalog/...
    path("pricing/", include("pricing.urls")),  # /api/v1/pricing/...
    path("pages/", include("pages.urls")),  # /api/v1/pages/...
    path("orders/", include("orders.urls")),  # /api/v1/orders/...
    path("standing/", include("standing.urls")),  # /api/v1/standing/... (regular orders)
    path("marketing/", include("marketing.urls")),  # /api/v1/marketing/... (root site)
]
