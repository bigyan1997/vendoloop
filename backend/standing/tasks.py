"""Background jobs for standing orders (scheduled in settings: CELERY_BEAT_SCHEDULE)."""

import logging

from celery import shared_task

from tenants.selectors import active_tenants

from . import services

logger = logging.getLogger(__name__)


@shared_task
def generate_standing_orders() -> int:
    """Nightly at 1:00 am Sydney: make the next 14 days of orders from every active regular
    order, one wholesaler at a time. Safe to run twice. One wholesaler failing doesn't stop
    the others."""
    made = 0
    for tenant in active_tenants():
        try:
            made += services.generate_for_tenant(tenant)
        except Exception:
            logger.exception("Standing orders failed for tenant %s", tenant.pk)
    logger.info("Standing orders: %s orders made", made)
    return made
