"""Order emails. Plain text; templates in templates/orders/email/. Sent after the database
commit (transaction.on_commit), so a failed order never emails anyone."""

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from accounts.selectors import admin_memberships, customer_contact_emails
from tenants.selectors import tenant_url

from .models import Order


def _send(template: str, to: list[str], context: dict) -> None:
    to = sorted(set(filter(None, to)))
    if not to:
        return
    subject, _, body = render_to_string(f"orders/email/{template}.txt", context).partition("\n")
    send_mail(subject.strip(), body.strip() + "\n", settings.DEFAULT_FROM_EMAIL, to)


def _context(order: Order) -> dict:
    return {
        "order": order,
        "tenant": order.tenant,
        "customer": order.customer,
        "lines": order.lines.filter(removed_at__isnull=True),
        "day": order.delivery_date.strftime("%A %d/%m/%Y"),
    }


def _office_emails(tenant) -> list[str]:
    if tenant.orders_email:
        return [tenant.orders_email]
    return [m.user.email for m in admin_memberships(tenant)]


def order_placed(order_id: int) -> None:
    order = Order.objects.select_related("tenant", "customer").get(pk=order_id)
    context = _context(order)
    _send(
        "order_placed",
        customer_contact_emails(order.customer),
        {**context, "link": tenant_url(order.tenant, f"/orders/{order.number}")},
    )
    _send(
        "order_received",
        _office_emails(order.tenant),
        {**context, "link": tenant_url(order.tenant, f"/admin/orders/{order.number}")},
    )


def order_cancelled(order_id: int) -> None:
    order = Order.objects.select_related("tenant", "customer").get(pk=order_id)
    _send(
        "order_cancelled",
        customer_contact_emails(order.customer),
        {**_context(order), "link": tenant_url(order.tenant, f"/orders/{order.number}")},
    )
