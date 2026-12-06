from django.urls import path

from . import views

urlpatterns = [
    path("tenant-config", views.tenant_config_view, name="tenant-config"),
]
