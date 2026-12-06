from django.urls import path

from . import views

urlpatterns = [
    path("login", views.login_view, name="login"),
    path("token/refresh", views.refresh_view, name="token-refresh"),
    path("logout", views.logout_view, name="logout"),
    path("me", views.me_view, name="me"),
    path("signup", views.signup_view, name="signup"),
    path("verify-email", views.verify_email_view, name="verify-email"),
    path("resend-verification", views.resend_verification_view, name="resend-verification"),
    path("apply", views.apply_view, name="apply"),
    path("password-reset", views.password_reset_view, name="password-reset"),
    path(
        "password-reset/confirm",
        views.password_reset_confirm_view,
        name="password-reset-confirm",
    ),
    path("password-change", views.password_change_view, name="password-change"),
    path("google/start", views.google_start_view, name="google-start"),
    path("google/callback", views.google_callback_view, name="google-callback"),
    path("google/complete", views.google_complete_view, name="google-complete"),
    path("customers", views.customer_list_view, name="customer-list"),
    path("customers/<int:pk>", views.customer_detail_view, name="customer-detail"),
    path("customers/<int:pk>/approve", views.customer_approve_view, name="customer-approve"),
    path("customers/<int:pk>/reject", views.customer_reject_view, name="customer-reject"),
    path("staff", views.invite_staff_view, name="invite-staff"),
    path("invitations", views.invitation_list_view, name="invitation-list"),
    path("invitations/lookup", views.invitation_lookup_view, name="invitation-lookup"),
    path("invitations/accept", views.invitation_accept_view, name="invitation-accept"),
    path("invitations/<int:pk>/resend", views.invitation_resend_view, name="invitation-resend"),
    path("invitations/<int:pk>/revoke", views.invitation_revoke_view, name="invitation-revoke"),
]
