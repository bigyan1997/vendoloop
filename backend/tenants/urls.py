from django.urls import path

from . import views

urlpatterns = [
    path("tenant-config", views.tenant_config_view, name="tenant-config"),
    path("tenant-settings/ordering", views.ordering_settings_view, name="ordering-settings"),
    path("tenant-settings/branding", views.branding_view, name="branding-settings"),
    path("tenant-settings/overview", views.overview_view, name="admin-overview"),
]
