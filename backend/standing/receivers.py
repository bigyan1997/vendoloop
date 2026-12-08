"""Listens to the orders module (orders/signals.py), so orders never imports standing."""

from django.dispatch import receiver

from orders.signals import order_cancelled


@receiver(order_cancelled)
def remember_office_skip(sender, order, source, **kwargs):
    """The office cancelled one delivery of a regular order: don't make it again tonight."""
    if source == "office" and order.standing_order_id is not None:
        from .services import remember_skip

        remember_skip(order, user=order.cancelled_by)
