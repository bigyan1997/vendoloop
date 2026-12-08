from django.db import transaction
from django.db.models import F

from . import emails
from .models import WaitlistEntry


@transaction.atomic
def join_waitlist(**data) -> WaitlistEntry:
    """Save a wholesaler's request to join. Asking again with the same email updates their
    entry (newest details win) instead of adding a duplicate. Emails them a thank-you and
    tells the Vendoloop team, after the save commits."""
    email = data.pop("email")
    entry, created = WaitlistEntry.objects.select_for_update().get_or_create(
        email=email, defaults=data
    )
    if not created:
        for key, value in data.items():
            setattr(entry, key, value)
        entry.times_submitted = F("times_submitted") + 1
        entry.save()
        entry.refresh_from_db()
    transaction.on_commit(lambda: emails.waitlist_joined(entry.pk))
    return entry
