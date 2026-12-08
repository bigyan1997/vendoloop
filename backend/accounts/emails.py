"""Emails sent by accounts. Plain text for now; templates in templates/accounts/email/.

In development they're printed in the Django terminal. In production they go through
Postmark over SMTP (no extra library).
"""

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from common.time import to_sydney
from tenants.selectors import tenant_url


def _send(template: str, to: list[str], context: dict) -> None:
    subject, _, body = render_to_string(f"accounts/email/{template}.txt", context).partition("\n")
    send_mail(subject.strip(), body.strip() + "\n", settings.DEFAULT_FROM_EMAIL, to)


def sydney_time_text(when) -> str:
    """e.g. 08/12/2026 2:05 pm (Sydney time)"""
    local = to_sydney(when)
    return local.strftime("%d/%m/%Y ") + local.strftime("%I:%M %p").lstrip("0").lower()


def new_sign_in(user, session, site_name: str) -> None:
    _send(
        "new_sign_in",
        [user.email],
        {
            "user": user,
            "site_name": site_name,
            "when": sydney_time_text(session.created_at),
            "device": session.user_agent or "an unknown device",
            "ip": session.ip_address or "unknown",
        },
    )


def verify_email(user, tenant, link: str) -> None:
    _send("verify_email", [user.email], {"user": user, "tenant": tenant, "link": link})


def already_have_account(email: str, tenant, link: str) -> None:
    _send("already_have_account", [email], {"tenant": tenant, "link": link})


def application_received(admin_emails: list[str], customer, link: str) -> None:
    if admin_emails:
        _send(
            "application_received",
            admin_emails,
            {"customer": customer, "tenant": customer.tenant, "link": link},
        )


def application_decided(user_emails: list[str], customer, link: str) -> None:
    template = "application_approved" if customer.can_order else "application_rejected"
    _send(template, user_emails, {"customer": customer, "tenant": customer.tenant, "link": link})


def invitation(invite, link: str) -> None:
    if invite.customer_id:
        template = "invite_customer"
    elif invite.role == "tenant_owner":
        template = "invite_owner"  # a new wholesaler's first owner (set up by Vendoloop)
    else:
        template = "invite_staff"
    _send(
        template,
        [invite.email],
        {
            "invite": invite,
            "tenant": invite.tenant,
            "customer": invite.customer,
            "link": link,
            "site": tenant_url(invite.tenant, "/"),
        },
    )


def password_reset(user, link: str) -> None:
    _send("password_reset", [user.email], {"user": user, "link": link})


def password_changed(user, request_ip: str | None) -> None:
    from django.utils import timezone

    _send(
        "password_changed",
        [user.email],
        {"user": user, "when": sydney_time_text(timezone.now()), "ip": request_ip or "unknown"},
    )


def security_alert(user, action: str, request_ip: str | None) -> None:
    """e.g. action="Two-factor sign-in was turned on"."""
    from django.utils import timezone

    _send(
        "security_alert",
        [user.email],
        {
            "user": user,
            "action": action,
            "when": sydney_time_text(timezone.now()),
            "ip": request_ip or "unknown",
        },
    )
