"""Background jobs for orders (scheduled in settings: CELERY_BEAT_SCHEDULE)."""

import logging

from celery import shared_task

from tenants.selectors import active_tenants

from . import services

logger = logging.getLogger(__name__)


@shared_task
def lock_due_orders() -> int:
    """Every 5 minutes: save "Locked" on orders whose cutoffs have passed, one wholesaler at a
    time. Safe to run twice."""
    total = 0
    for tenant in active_tenants():
        total += services.lock_due_orders(tenant)
    if total:
        logger.info("Locked %s orders", total)
    return total
