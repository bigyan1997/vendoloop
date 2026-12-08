"""Waitlist emails. Plain text; templates in templates/marketing/email/."""

import logging

from django.conf import settings
from django.core.mail import send_mail
from django.template.loader import render_to_string

from .models import WaitlistEntry

logger = logging.getLogger(__name__)


def _send(template: str, to: str, context: dict) -> None:
    subject, _, body = render_to_string(f"marketing/email/{template}.txt", context).partition("\n")
    send_mail(subject.strip(), body.strip() + "\n", settings.DEFAULT_FROM_EMAIL, [to])


def waitlist_joined(entry_id: int) -> None:
    entry = WaitlistEntry.objects.get(pk=entry_id)
    context = {"entry": entry, "platform_url": settings.PLATFORM_URL}
    _send("waitlist_thanks", entry.email, context)
    if settings.WAITLIST_NOTIFY_EMAIL:
        _send("waitlist_new", settings.WAITLIST_NOTIFY_EMAIL, context)
    else:
        logger.info("WAITLIST_NOTIFY_EMAIL is empty: no team alert sent for entry %s", entry.pk)
