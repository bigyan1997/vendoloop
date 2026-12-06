from django.urls import path

from . import views

urlpatterns = [
    path("login", views.login_view, name="login"),
    path("token/refresh", views.refresh_view, name="token-refresh"),
    path("logout", views.logout_view, name="logout"),
    path("me", views.me_view, name="me"),
]
