from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    # Django's built-in admin is for us (platform staff), not wholesalers.
    # It lives at /django-admin/ because /admin is the wholesaler admin in the React app.
    path("django-admin/", admin.site.urls),
    # All API routes are versioned. See config/api_v1.py.
    path("api/v1/", include("config.api_v1")),
]

# Development only: Django serves uploaded files itself (static() does nothing when DEBUG is
# off). TODO(phase3): in production a volume + web server, or Cloudinary, serves them.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
