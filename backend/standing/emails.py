"""Standing-order emails. Plain text; templates in templates/standing/email/. Only one kind:
products left out of a generated order (no email for every order made: too noisy)."""

from datetime import date

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from accounts.selectors import customer_contact_emails
from tenants.selectors import tenant_url

from .models import StandingOrder
from .selectors import WEEKDAYS


def products_left_out(
    standing_order_id: int, delivery_date: date, names: list[str], order_id: int | None
) -> None:
    standing_order = StandingOrder.objects.select_related("tenant", "customer").get(
        pk=standing_order_id
    )
    tenant = standing_order.tenant
    to = sorted(set(filter(None, customer_contact_emails(standing_order.customer))))
    if not to:
        return
    order = standing_order.orders.filter(pk=order_id).first() if order_id else None
    link = tenant_url(tenant, f"/orders/{order.number}" if order else "/regular-orders")
    text = render_to_string(
        "standing/email/products_left_out.txt",
        {
            "tenant": tenant,
            "weekday": WEEKDAYS[standing_order.weekday],
            "day": delivery_date.strftime("%A %d/%m/%Y"),
            "names": names,
            "order": order,
            "link": link,
        },
    )
    subject, _, body = text.partition("\n")
    send_mail(subject.strip(), body.strip() + "\n", settings.DEFAULT_FROM_EMAIL, to)
