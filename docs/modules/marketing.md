# `marketing`: Vendoloop's own website

## What it's for

The root domain (`vendoloop.com.au`, and `www.`) is Vendoloop's own website: homepage,
pricing, "Start free trial", "Log in" (find your ordering site), privacy and terms. The only
backend part is the **waitlist**: wholesalers asking to join. Until Stripe billing exists
(phase 3) there's no instant sign-up: the Vendoloop team reads the waitlist and creates each
account by hand (`python manage.py create_tenant ...`).

The pages themselves are in `frontend/src/marketing/` (see [frontend.md](../frontend.md)).

## Models

### `WaitlistEntry` (not a tenant model: these are Vendoloop's own prospects)

| Field | Meaning |
|---|---|
| `business_name`, `contact_name` | Single line only (no line breaks: they go into email subjects) |
| `email` | **Unique**, stored lower case. Asking again updates the same entry |
| `phone` | Optional |
| `sells` | bakery, coffee, produce, meat_seafood, dairy, beverages, dry_goods, other |
| `customers` | under_30, 30_150, over_150, not_sure (roughly matches the plan limits) |
| `plan` | starter, growth, pro, not_sure (filled in from the pricing card they clicked) |
| `wants_demo` | Ticked by "Book a demo" |
| `message` | Optional, 1,000 characters |
| `status`, `staff_notes` | For the team: new → contacted → account set up / not a fit |
| `tenant` | The wholesaler this entry became (set by **Set up account**; one entry per wholesaler) |
| `times_submitted` | How many times they sent the form |

Only platform staff see entries: **Django admin → Vendoloop website → Waitlist** (needs
two-factor). There's no API to read them.

## Functions to call

- `services.join_waitlist(**fields)`: saves (or updates) the entry, then after the commit
  emails the person a thank-you and the team an alert (`emails.waitlist_joined`).
- `services.set_up_account(request, entry, name=, slug=)`: turns an entry into a wholesaler.
  All or nothing: creates the tenant on the trial plan (Growth), invites the person as its
  **owner** (the "Your Vendoloop account is ready" email, sent after the commit), links the
  entry to the tenant, sets its status to "Account set up" and writes
  `waitlist.account_set_up` to the audit log. Refuses an entry that already has an account.

## Setting up an account (Django admin)

Open the entry in **Django admin → Vendoloop website → Waitlist** and click **Set up account**
(top right), or tick one entry in the list and choose **Set up account for the selected entry**
from the actions menu. The form suggests:

- **Business name** without "Pty Ltd" (cafés see this name everywhere on the site)
- **Web address** from that name, e.g. `harbour-bakehouse` → `harbour-bakehouse.vendoloop.com.au`

Both can be changed. A bad or taken address shows an error and creates nothing. Only
superusers (or staff given "Can add tenant") can do it. Afterwards the button disappears and
the entry shows the wholesaler it became.

## API endpoints

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/marketing/waitlist` | Anyone, **root domain only** | `{business_name, contact_name, email, phone?, sells, customers, plan?, wants_demo?, message?, turnstile_token, website}` → 202 `{detail}` |

Always the same 202 answer for a new or an existing email, so the form can't be used to find
out who has signed up.

## Business rules

1. **Root domain only.** On a wholesaler's address it's a 404.
2. **Bot protection:** Turnstile check (fails closed), the hidden `website` honeypot (a bot
   that fills it gets a fake success), the `X-Requested-With` header.
3. **Rate limits:** 10 an hour per IP address, 3 an hour per email (`waitlist_ip`,
   `waitlist_email`).
4. **Emails:** a plain-text thank-you to the person; an alert to `WAITLIST_NOTIFY_EMAIL`
   (environment variable; empty = no alert, dev default `team@vendoloop.test`).
5. **No IP address or other tracking is stored**: only what the form asks for.

## Plans and prices (what the website shows)

AUD a month, ex GST. 14-day free trial of Growth. Orders are never limited, no per-order fees.
Change these in `frontend/src/marketing/content.js` and here together.

| | Starter $99 | Growth $249 | Pro $449 |
|---|---|---|---|
| Café customers | 30 | 150 | Unlimited |
| Products / price lists | 300 / 2 | 2,000 / 10 | Unlimited |
| Admin users / sales reps | 1 / 0 | 5 / 2 | 15 / 10 |
| Standing orders + cutoffs, branded portal, landing page | Yes | Yes | Yes |
| Custom domain, Xero sync, supplier production lists | No | Yes | Yes |
| Email/file to cart | No | Excel/CSV | + PDF, Word, AI |
| OptimoRoute | CSV export | API push + courier login | Two-way sync, ETAs, proof of delivery |
| Driver app, outgoing webhooks/API, priority support | No | No | Yes |

Add-ons: extra reps, extra users, onboarding.

## Settings

- `WAITLIST_NOTIFY_EMAIL`: who gets "New waitlist entry" emails.
- Throttle rates `waitlist_ip` and `waitlist_email` in `config/settings/base.py`.

## Tests

`marketing/tests/test_set_up_account.py` (15 tests): creates the wholesaler, owner invite and
welcome email, audit entry; the button and suggestions; bad, reserved and taken addresses
create nothing; can't set up twice; the list action; staff without the permission and
signed-out people are refused; the `create_tenant` command still only prints the link.

`marketing/tests/test_waitlist.py` (25 tests): saving and both emails, no alert without an
address, updating instead of duplicating, same answer for new/existing emails, optional
fields, every bad field (including line breaks in names), bot check, honeypot, app header,
root domain only (and `www.`), no reading through the API, rate limits, Django admin.
`tenants/tests` cover `www.` and the `platform_site` code on `tenant-config`.

```
cd backend && source .venv/bin/activate && pytest marketing
```
