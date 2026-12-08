from django.db import transaction
from django.db.models import F

from accounts import audit
from accounts.invitations import create_owner_invitation
from common.errors import DomainError
from tenants.models import Tenant
from tenants.services import DEFAULT_PLAN_CODE, create_tenant

from . import emails
from .models import WaitlistEntry


class AccountAlreadySetUp(DomainError):
    code = "account_already_set_up"
    default_message = "An account has already been set up for this entry."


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


@transaction.atomic
def set_up_account(request, entry: WaitlistEntry, *, name: str, slug: str) -> Tenant:
    """Turn a waitlist entry into a wholesaler: create it on the trial plan (Growth), invite
    the person who asked as its owner (emailed after the commit), and mark the entry done.
    All or nothing: if the address is taken or invalid, nothing is created.

    Raises django ValidationError (bad name/address) or AccountAlreadySetUp."""
    entry = WaitlistEntry.objects.select_for_update().get(pk=entry.pk)
    if entry.tenant_id is not None:
        raise AccountAlreadySetUp()
    # TODO(phase3): Stripe trial (14 days of Growth) starts here.
    tenant = create_tenant(name=name, slug=slug, plan_code=DEFAULT_PLAN_CODE)
    create_owner_invitation(tenant, email=entry.email, full_name=entry.contact_name, send=True)
    entry.tenant = tenant
    entry.status = WaitlistEntry.Status.SET_UP
    entry.save(update_fields=["tenant", "status", "updated_at"])
    audit.record(
        "waitlist.account_set_up",
        tenant=tenant,
        actor=request.user,
        target=entry,
        request=request,
        slug=tenant.slug,
        owner_email=entry.email,
    )
    return tenant
