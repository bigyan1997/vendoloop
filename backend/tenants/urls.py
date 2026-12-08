from django.urls import path

from . import views

urlpatterns = [
    path("tenant-config", views.tenant_config_view, name="tenant-config"),
    path("tenant-settings/ordering", views.ordering_settings_view, name="ordering-settings"),
    path("tenant-settings/branding", views.branding_view, name="branding-settings"),
    path("tenant-settings/logo", views.logo_view, name="logo"),
    path("tenant-settings/cover", views.cover_view, name="cover"),
    path("tenant-settings/landing", views.landing_view, name="landing-settings"),
    path("tenant-settings/overview", views.overview_view, name="admin-overview"),
    path("tenant-settings/holidays", views.holidays_view, name="holidays"),
    path("tenant-settings/holidays/<int:pk>", views.holiday_view, name="holiday"),
]
