# `accounts`: people, cafés and logins

## What it's for

Who can sign in, and what they can do at each wholesaler. It also holds the **café businesses**
(customers) and their approval status, and an audit log of important actions.

Built in steps. Done so far: **step 1** (models, Argon2, audit log), **step 2** (login, tokens, sessions) and
**step 3** (café signup, email confirmation, approval queue, bot protection) **step 4**
(Continue with Google) **step 5** (invitations),
**step 6** (password reset and change) and **step 7** (two-factor sign-in, signed-in devices).

## The big idea: one login, a membership per wholesaler

A **User** is one person across all of Vendoloop. They sign in with their email.
A **Membership** gives that person access to **one** wholesaler, with a role.

Example: Sam runs Little Bean Café, which buys from Northside and from The Bakehouse.

```
User: sam@littlebean.com.au  (one password)
 ├─ Membership → Northside Provisions, role "café user", customer "Little Bean Café" (approved)
 └─ Membership → The Bakehouse,        role "café user", customer "Little Bean Café" (pending)
```

Northside and The Bakehouse each have their **own** Customer record for Little Bean Café, and
each approves it separately. Neither can see the other's.

## Models

### `User`

| Field | Meaning |
|---|---|
| `email` | The login. Stored lowercase, unique ignoring case (`Sam@x.com` = `sam@x.com`) |
| `full_name`, `phone` | Contact details |
| `email_verified_at` | When they confirmed their email (or signed in with Google). Empty = not confirmed |
| `is_staff` | **Vendoloop platform staff only** (our Django admin). Wholesaler roles are on Membership |
| `token_version` | Every login token carries this number. Increasing it **signs the person out everywhere** |

A user created without a password (e.g. Google-only) has an *unusable* password: no password
can ever match it.

### `Customer` (a café; belongs to one wholesaler)

| Field | Meaning |
|---|---|
| `business_name`, `abn`, `phone` | ABN checked with the ATO checksum; phone must look Australian |
| `street`, `suburb`, `state`, `postcode` | Delivery address. `state` is NSW, VIC, QLD, WA, SA, TAS, ACT or NT; postcode is 4 digits |
| `status` | `unverified` → `pending` → `approved` or `rejected` (see below) |
| `decided_at`, `decided_by` | When and by whom it was approved or rejected |
| `reference_code` | Optional account code (e.g. from the accounting system). Unique per wholesaler, ignoring case, when filled in |
| `activity` | Optional customer type (`CustomerActivity`: the wholesaler's own list, e.g. Café, Hotel, Coffee cart). A type in use can't be deleted |
| `ordering_paused`, `ordering_paused_note` | Ordering on hold. The customer still signs in and browses (with a "paused" message) but can't order. The note is only for the wholesaler |
| `minimum_order_override` | Their own minimum order per delivery day (ex GST). Empty = the wholesaler's; `0` = no minimum for them |
| `payment_terms_days_override` | Their own payment terms (0 to 90 days). Empty = the wholesaler's |

Statuses:

| Status | Meaning | Wholesaler sees it? | Can order? |
|---|---|---|---|
| `unverified` | Applied with email + password, hasn't clicked the confirmation link | No | No |
| `pending` | Waiting for the wholesaler | Yes, in the approval queue | No |
| `approved` | Approved | Yes | **Yes** |
| `rejected` | Not approved. They can't reapply themselves | Yes | No |

`customer.can_order` is `True` only when approved (it decides portal access).
**`services.ensure_can_place_orders(customer)`** is what the orders module must call before
creating or changing an order: it raises `not_approved` or `ordering_paused` (403).

### `Membership` (a person's access to one wholesaler)

| Field | Meaning |
|---|---|
| `user`, `tenant` | Who, and which wholesaler. **One membership per person per wholesaler** |
| `role` | `tenant_owner`, `tenant_staff` (together: "admins") or `customer_user` (café) |
| `customer` | The café they order for. Required for café users, not allowed for staff (enforced by the database) |
| `is_active` | Switch off access without deleting anything |

`sales_rep` and `driver` roles come later.

### `Invitation` (a one-time link to join a wholesaler)

| Field | Meaning |
|---|---|
| `email`, `full_name` | Who it's for |
| `role` | `customer_user` (with `customer`), `tenant_staff` or `tenant_owner` |
| `token_hash` | **SHA-256 of the link's token.** The token itself is only ever in the email |
| `expires_at` | 7 days after sending (or re-sending) |
| `accepted_at`, `revoked_at` | Used or cancelled. Either way the link is dead |
| `invited_by` | Who sent it |

### `TwoFactorDevice` and `BackupCode`

A person's authenticator app: the shared secret (**encrypted**), when it was confirmed, and the
last time step used (so a code can't be replayed). Ten backup codes per person, each stored as
a **SHA-256 hash** and usable once.

### `LoginSession` (one signed-in device)

Created at every sign-in: which user, which site, a **hash** of the browser's random device
cookie, browser (user agent), IP, and when it was last used. Refresh tokens carry its id.
Revoking it stops that device refreshing. Used for "new sign-in" alerts now, and the
signed-in devices list later.

### `AuditEvent` (append-only)

Who did what, when and from which IP: e.g. `customer.approved`. Written with
`accounts.audit.record("customer.approved", tenant=..., actor=..., target=..., request=...)`.
Read-only in the Django admin, even for platform staff. Money, dates and times passed as extra
details are stored as text (`"12.50"`, `"2026-12-08"`).

## Signing in (step 2)

### How the tokens work

| | Access token | Refresh token |
|---|---|---|
| Lives | **10 minutes** | **14 days** |
| Stored | In the page's memory only (never localStorage) | httpOnly cookie `vl_refresh`: JavaScript can't read it |
| Sent | `Authorization: Bearer <token>` on API calls | Automatically, but **only** to `/api/v1/accounts/...` |
| Cookie flags | n/a | `Secure` (HTTPS only, production), `SameSite=Strict` |

Both tokens carry three extra facts, checked on every use:

- `tenant_id`: the site they were issued on. **A Northside token is refused on Bakehouse's site**
  ("This sign-in is for a different site").
- `ver`: the user's `token_version`. Increasing it (`sign_out_everywhere(user)`) makes **every**
  token stop working at once.
- `sid`: the `LoginSession`. Signing out a device closes it.

**Rotation:** each refresh swaps the refresh token for a new one and cancels the old one.
If a cancelled token is used again more than 30 seconds later, someone may have copied it, so
the person is **signed out everywhere** automatically. (Within 30 seconds it's treated as two
tabs refreshing at once and simply refused.)

**Cookie endpoints need `X-Requested-With: XMLHttpRequest`.** Our own app always sends it; a
malicious page on another site can't add it to a request without the browser blocking it.

### Endpoints

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/accounts/login` | Anyone (rate-limited) | `{email, password}` → `{access, user, membership}` + sets the refresh cookie |
| POST | `/api/v1/accounts/token/refresh` | Anyone with the cookie | New access token + new refresh cookie |
| POST | `/api/v1/accounts/logout` | Anyone | Cancels this device's refresh token, closes its session (204) |
| GET | `/api/v1/accounts/me` | Signed in | Who I am, and my membership **on this site** (or `null`) |

Example `me` for a café user:

```json
{
  "user": { "id": 1, "email": "demo@littlebean.com.au", "full_name": "Demo Café User", "email_verified": true },
  "membership": {
    "role": "customer_user",
    "customer": { "id": 1, "business_name": "Little Bean Café", "status": "approved", "can_order": true }
  }
}
```

A signed-in person with no membership on this site gets `"membership": null` (e.g. someone
about to apply to a second wholesaler).

### Rules

- **Wrong password and unknown email get the same answer** (401, "Email or password is
  incorrect.") and take the same time, so the login form can't be used to find accounts.
- **Unconfirmed emails can't sign in** (403 `email_not_verified`), but only after a correct
  password, so this doesn't reveal anything either.
- **Rate limits:** 20 attempts a minute per IP, 20 an hour per email address. Over that: 429.
  Counters live in the Postgres cache table (`vendoloop_cache`).
- **New-sign-in alert:** signing in from a browser that person hasn't used before emails them
  (site, Sydney time, device, IP). Not sent on their very first sign-in.
- Every sign-in, successful or not, goes in the audit log.

### Permission classes (`accounts/permissions.py`)

Use with the default "must be signed in". All check the membership **on the current site**.

| Class | Allows |
|---|---|
| `IsTenantMember` | Anyone with an active membership here |
| `IsTenantAdmin` | Owners and staff |
| `IsTenantOwner` | Owners only |
| `IsApprovedCustomer` | Café users whose café is **approved**. Every ordering endpoint will use this |

## Café signup and approval (step 3)

### The journey

1. **Signs up** on the wholesaler's site: business name, ABN, contact name, phone, email,
   password, delivery address. Login and café are created; café status `unverified`.
2. **Confirms their email** with the link we send (works for 3 days). Status → `pending`, and
   the wholesaler's owners and staff get an email.
3. **Can sign in**, but `me` shows `can_order: false`; the portal shows a "pending" screen.
4. **The wholesaler approves or rejects** it in the queue. The café gets an email.
5. Approved: `can_order: true`.

Someone who **already has a login** (e.g. ordering from another wholesaler) signs in on the new
wholesaler's site and sends the business details to `apply` instead. No new password, and the
application is `pending` straight away (their email is already confirmed).

### Endpoints

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/accounts/signup` | Public, on a wholesaler's site | Business details + `contact_name`, `email`, `password`, `turnstile_token` → 202 |
| POST | `/api/v1/accounts/verify-email` | Public | `{token}` from the email link → confirms |
| POST | `/api/v1/accounts/resend-verification` | Public | `{email, turnstile_token}` → 202 |
| POST | `/api/v1/accounts/apply` | Signed in, no account here yet | Business details → 201 `pending` |
| GET | `/api/v1/accounts/customers?status=pending` | Owners and staff | The approval queue (also `approved`, `rejected`) |
| GET | `/api/v1/accounts/customers/{id}` | Owners and staff | One café with its contacts |
| PATCH | `/api/v1/accounts/customers/{id}` | Owners and staff | Edit business details (name, ABN, phone, address). Audit-logged (`customer.updated`) |
| POST | `/api/v1/accounts/customers/{id}/approve` | Owners and staff | Approve (checks the plan's customer limit) |
| POST | `/api/v1/accounts/customers/{id}/reject` | Owners and staff | Reject |

The email link is `https://{wholesaler}/verify-email#token=...`. The token is after `#` so it
never reaches server logs or other sites. The page posts it to `verify-email`.

### Rules

- **Signup always answers the same** ("Thanks! Check your email for the next step."), even if
  the email already has a login, and does the same amount of work so the timing matches. An
  existing owner gets an email: "you already have a Vendoloop login, sign in to apply".
  Nothing about their account changes.
- `resend-verification` also always answers the same; only an unconfirmed login gets an email.
- The wholesaler **never sees** `unverified` signups.
- **Plan limit:** approving checks `customers` against **approved** cafés only (pending
  doesn't count). Over the limit: 403 `plan_limit_reached`, and nothing changes. The wholesaler
  row is locked during approval so two approvals at once can't both slip under the limit.
- Only `pending` can be approved or rejected (else 400 `not_pending`).
- **Rejected cafés can't reapply** themselves (403 `application_rejected`).
- Another wholesaler's café returns **404** (not 403), so IDs can't be probed.
- Every signup, confirmation, approval and rejection is in the audit log.
- Emails are sent only after the database change is saved, so a failed request never sends one.

### Bot protection

| Layer | Where | How |
|---|---|---|
| **Cloudflare Turnstile** | signup, login, resend | The page sends `turnstile_token`; we check it with Cloudflare. **Fails closed**: no secret configured or Cloudflare unreachable = refused |
| **Honeypot** | signup | Hidden field `website`. If filled, we answer "Thanks!" and quietly drop it |
| **Rate limits** | everything public | Signup 10/hour per IP and 5/hour per email; resend 10/hour per IP and 3/hour per email; apply 10/hour per person |
| **Breached passwords** | any new password | Checked against Have I Been Pwned (and live while typing, see below). Only the first 5 characters of the password's SHA-1 hash are sent; the password never leaves our server. If the service is down, the other rules still apply |

**Live password checklist.** Wherever someone chooses a new password (apply, accept an
invite, reset, change), `shared/components/NewPasswordField.jsx` shows ticks as they type
(10+ characters, not only numbers, not their name or email, not in a data breach) and a
strength bar (Too weak → Very strong). For the breach tick, the **browser** hashes the password
(SHA-1) and calls `GET /api/v1/accounts/password-check/<first 5 hash characters>`; we return
the leaked hash endings for that prefix (from Have I Been Pwned, cached for a day) and the
browser compares them itself. So neither the password nor its full hash reaches our server.
Only checked once the password is 10+ characters and typing pauses for half a second.
Rate-limited to 300 an hour per IP. If Have I Been Pwned is down, it answers
`{"available": false}` and the tick says it couldn't check. The ticks are only a guide:
the server checks every rule again when the form is sent.

**Rate limits in development** are off (`RATE_LIMITS_ENABLED`, see docs/security.md), so you
can sign in and test forms as often as you like. Tests and production keep them on.

**Turnstile in development** uses Cloudflare's official always-pass test keys, so any token works
locally. Production needs real keys in `TURNSTILE_SECRET_KEY` (and the site key in the frontend).

## Continue with Google (step 4)

### Why it goes through a central address

Google only accepts sign-ins from addresses registered in advance, and won't take a wildcard
like `*.vendoloop.com.au`. So every wholesaler's site uses one central address and comes back:

```
northside.vendoloop.com.au   [Continue with Google]
  → vendoloop.com.au/api/v1/accounts/google/start?tenant=northside&ts=<Turnstile token>
  → Google: person picks their account
  → vendoloop.com.au/api/v1/accounts/google/callback      (we check everything here)
  → northside.vendoloop.com.au/auth/google#code=<one-time code>
  → the page POSTs the code to /api/v1/accounts/google/complete → signed in
```

If they're new here (`membership: null`), the page shows the business details form and posts
it to `apply`. Their email is already confirmed by Google, so the application goes straight
to the wholesaler.

### Protections

| Protection | What it stops |
|---|---|
| **state** (random; kept on our server and in an httpOnly cookie on the central site; must match both; works once) | Someone tricking your browser into finishing *their* Google sign-in |
| **PKCE** (S256) | A stolen Google code being used by anyone but our server |
| **nonce** | Replaying an old Google identity token |
| **Identity token checked by Google's library**: signature, audience = our client id, issuer, expiry | Forged or borrowed tokens |
| **Google must say the email is verified** | Unverified Google accounts |
| **Only ever redirects to a real, active wholesaler's site** (or Vendoloop's own) | Being used to bounce people to a scam site |
| **Hand-off code: 60 seconds, works once, only on its own wholesaler's site**, in the `#` part of the URL | Codes being reused or leaking into logs |
| Turnstile and rate limits on start | Bots |

### Linking accounts

| Situation | Result |
|---|---|
| Google id seen before | Signs in to that login |
| A **confirmed** login with the same email | Google is linked to it; the password keeps working too |
| An **unconfirmed** login with the same email | Someone may have signed up with this person's email. Google proves the real owner is here, so **that password is removed, every session is signed out**, and the account is theirs (audited as `account.claimed_by_google`). Any application it made now goes to the wholesaler |
| Nobody | A new login with **no password** (Google only), email confirmed |
| A switched-off login | Refused (`account_disabled`) |

Errors come back to the wholesaler's sign-in page as `#google_error=<code>`:
`google_sign_in_failed`, `google_not_configured`, `bot_check_failed`, `account_disabled`.

### Endpoints

| Method | URL | Where | Does |
|---|---|---|---|
| GET | `/api/v1/accounts/google/start?tenant=&ts=` | Central address | Redirects to Google |
| GET | `/api/v1/accounts/google/callback` | Central address | Google returns here; redirects to the wholesaler's site |
| POST | `/api/v1/accounts/google/complete` | Wholesaler's site | `{code}` → same reply as `login` |

### Setting up Google (one-off, about 10 minutes)

1. Go to https://console.cloud.google.com and create a project called "Vendoloop".
2. **APIs & Services → OAuth consent screen**: External; app name "Vendoloop"; your support
   email; scopes `openid`, `email`, `profile` only.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID** → "Web application".
4. **Authorised redirect URIs**, add both:
   - `http://localhost:5174/api/v1/accounts/google/callback` (development)
   - `https://vendoloop.com.au/api/v1/accounts/google/callback` (production)

   No "JavaScript origins" are needed: everything goes through the server.
5. Copy the client ID and secret into `backend/.env` as `GOOGLE_CLIENT_ID` and
   `GOOGLE_CLIENT_SECRET`. **Never commit them or paste them anywhere else.**

## Invitations (step 5)

### Who can invite whom

| Invite | Who sends it | Plan limit | Result |
|---|---|---|---|
| **Café** (`POST /customers`) | Owners and staff | `customers` (the café is approved straight away) | An approved café + an invite to its contact |
| **Team member** (`POST /staff`) | **Owners only** | `admin_users`: active owners and staff **plus** invitations still open | Staff membership |
| **First owner** | Vendoloop: **Set up account** on a waitlist entry (Django admin), or `create_tenant --owner-email` | n/a | Set up account emails the "Your Vendoloop account is ready" welcome (`invite_owner.txt`); the command prints the link in the terminal instead |

```bash
python manage.py create_tenant acme "Acme Bakery" --owner-email owner@acme.com.au --owner-name "Ann Lee"
```

### Accepting

The email links to `https://{wholesaler}/accept-invite#token=...`. The page first posts the token
to `invitations/lookup` to show the right form, then to `invitations/accept`. Both are POST so
the token never appears in a URL that gets logged.

| The invited email... | To accept |
|---|---|
| has no login yet | Choose a password (all the usual rules). The link proves they own the email |
| has a **confirmed** login | Be signed in as that person (e.g. with Google), **or** enter that login's password. Otherwise: 401 `needs_sign_in` |
| has an **unconfirmed** login | Choose a new password. The old one stops working and every session is signed out, because someone may have been squatting on the email |

Accepting signs them straight in (same reply as `login`). The link then stops working.

### Endpoints

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/accounts/customers` | Owners and staff | Add a café: business details + `contact_name`, `contact_email` |
| POST | `/api/v1/accounts/staff` | Owners | `{email, full_name}` |
| GET | `/api/v1/accounts/invitations` | Owners and staff | Invitations still open |
| POST | `/api/v1/accounts/invitations/{id}/resend` | Owners and staff (owners for team invites) | New link and 7 more days; the old link dies |
| POST | `/api/v1/accounts/invitations/{id}/revoke` | Same | Cancel it |
| POST | `/api/v1/accounts/invitations/lookup` | Public (rate-limited) | `{token}` → who it's for, and whether that email already has a login |
| POST | `/api/v1/accounts/invitations/accept` | Public (rate-limited) | `{token, password?, full_name?}` → signed in |

Another wholesaler's invitation returns 404. A link only works on its own wholesaler's site.

### Customer admin extras

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/accounts/customers/{id}/ordering-hold` | Owners and staff | `{"paused": true, "note": "..."}` pauses; `paused: false` resumes and clears the note. Who paused it (or last changed the note) and when are saved as `ordering_paused_by` / `ordering_paused_at` and shown next to the note. Audit-logged |
| POST | `/api/v1/accounts/customers/{id}/send-password-reset` | Owners and staff (20 an hour each) | `{email}` of one of this customer's logins → emails them a reset link. Audit-logged (`password.reset_sent_by_admin`). Nobody on the team sees or sets the password |
| POST | `/api/v1/accounts/customers/{id}/invite` | Owners and staff | Invite another person to order for this customer (`{email, full_name}`). Not for rejected customers |
| GET, POST | `/api/v1/accounts/activities` | Owners and staff | Customer types, each with `customer_count` |
| PATCH, DELETE | `/api/v1/accounts/activities/{id}` | Owners and staff | Rename; delete only when no customer has it |
| POST | `/api/v1/accounts/customers/{id}/view-as` | Owners and staff | Start viewing as this customer (see below) |
| POST | `/api/v1/accounts/view-as/end` | Owners and staff | Stop viewing as a customer |

`PATCH customers/{id}` and `POST customers` also take `reference_code`, `activity`,
`minimum_order_override` and `payment_terms_days_override` (`null` = use the wholesaler's).
`POST customers` takes `send_invite` (default `true`); with `false` the contact fields are
optional and no email is sent (invite someone later from the customer's page). The
customer list includes `last_signed_in_at`: the latest sign-in by anyone at that customer **on
this wholesaler's site** (sign-ins elsewhere don't count).

### View as customer

Staff can open the ordering site **as one customer sees it**, with their prices, their
products and their ordering hold, and (once orders exist) place an order on their behalf.

- `POST /api/v1/accounts/customers/{id}/view-as` (owners and staff, approved customers only)
  returns `{token, expires_at, customer}`. Only the token's SHA-256 is stored
  (`ViewAsSession`), and it lasts **60 minutes**.
- The browser sends the token as the `X-View-As` header. It's kept in `sessionStorage`, so it
  belongs to one tab and a reload keeps the view.
- The server accepts it only if all of these hold: same wholesaler, the **same staff member's**
  login, that person is still owner/staff with two-factor on, it isn't ended or expired, and the
  customer is still approved. Otherwise it's ignored and the request is a normal staff request.
  A stolen token on its own is useless.
- While it's valid, customer endpoints (`IsApprovedCustomer`, catalogue browse, and ordering
  later) act as that customer via `view_as.acting_customer(request)`. Account endpoints
  (password, two-factor, devices, team) ignore it: you're still yourself.
- `GET /me` adds `viewing_as {customer, expires_at}`.
- `POST /api/v1/accounts/view-as/end` ends it.
- Start and end are audit-logged (`customer.view_as_started` / `customer.view_as_ended`).
- Business rules are the same as for the customer: **no cutoff bypass**, and a paused customer
  can't be ordered for either.
- TODO(phase4): sales reps get it too.

### The team

| Method | URL | Who | Does |
|---|---|---|---|
| GET | `/api/v1/accounts/team` | Owners and staff | Everyone with admin access: name, email, role, two-factor on, `is_you`, since |
| POST | `/api/v1/accounts/team/{id}/remove` | Owners | Removes someone's access (not your own: `cannot_remove_self`) |

Removing a member **doesn't delete anything**: the membership is switched off, their signed-in
devices for this wholesaler are signed out at once, and it's audit-logged
(`team.member_removed`). Their login still works for any other wholesaler.

**Inviting a removed person again** works: accepting switches the old membership back on with
the new role, instead of failing because one already exists. Only active memberships block a
new invitation. The plan's admin-user limit counts active owners and staff plus open
invitations for owners or staff, so removed people free up a seat.

## Forgotten and changed passwords (step 6)

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/accounts/password-reset` | Public (Turnstile, rate-limited) | `{email, turnstile_token}` → always 202 with the same message |
| POST | `/api/v1/accounts/password-reset/confirm` | Public | `{uid, token, new_password}` → new password set |
| POST | `/api/v1/accounts/password-change` | Signed in | `{current_password, new_password}` → new tokens for this device |

The reset email links to `https://{site}/reset-password#uid=...&token=...` (after `#`, so it's
never logged).

Rules:
- **Reset links last 1 hour and work once.** They use Django's built-in tokens, which are tied
  to the current password and last sign-in, so they die as soon as either changes. Nothing
  about them is stored.
- Asking for a reset **always gets the same reply**; only a real, active login gets an email.
  Rate limits: 10 an hour per IP, 3 an hour per email.
- **Any password change or reset signs the person out everywhere** and emails them
  "Your Vendoloop password was changed" (Sydney time, IP).
- Changing a password keeps **this** device signed in (it gets fresh tokens) and signs out the
  rest. Resetting signs out everything; they then sign in with the new password.
- A reset also **confirms the email** (the link proves they own it), which releases any
  application that was waiting on confirmation.
- Someone who only uses Google can set a first password through "Forgot password".
  `password-change` tells them to (400 `no_password_yet`).
- Failed "current password" attempts are audited (`password.change_failed`).

## Two-factor sign-in and signed-in devices (step 7)

### Who needs it

| Who | Two-factor |
|---|---|
| Wholesaler **owners and staff** | **Required.** Until it's on, every admin endpoint answers 403 "Turn on two-factor sign-in to use the wholesaler admin." They can't turn it off |
| **Vendoloop platform staff** (Django admin) | **Required.** The `/django-admin/` sign-in form asks for the code too |
| **Cafés** | Optional. They can turn it on and off |

`me` includes `"two_factor": {"enabled": ..., "required": ...}` so the app knows when to send
someone to the setup screen.

### Signing in with it

Every sign-in path (password, Google, accepting an invitation) checks for two-factor. If it's
on, the reply is `{"two_factor_required": true, "challenge": "..."}` instead of tokens. The app
then posts `{challenge, code}` to `login/2fa`. `code` can be the 6-digit app code or a backup code.

- A challenge lasts **5 minutes**, works **once**, only on **its own site**, and dies after
  **5 wrong codes**. Wrong codes are audited (`login.two_factor_failed`).
- An app code works **once** (a copied code can't be replayed), with **±30 seconds** of clock
  drift allowed.
- Using a **backup code** sends an alert email.

### Setting it up

1. `POST 2fa/setup` → `{secret, otpauth_uri, qr_code}`. The app shows the URI as a QR code (and the
   secret as text for manual entry).
2. The person scans it in Google Authenticator, Microsoft Authenticator, 1Password, etc.
3. `POST 2fa/confirm {code}` → it's on, and the reply has **10 backup codes, shown once**.
   An alert email is sent.

For platform staff (and to reset a lost phone from the server):

```bash
python manage.py setup_two_factor ops@vendoloop.com.au           # first time
python manage.py setup_two_factor ops@vendoloop.com.au --reset   # lost phone
```

### Endpoints

| Method | URL | Who | Does |
|---|---|---|---|
| POST | `/api/v1/accounts/login/2fa` | Public (rate-limited) | `{challenge, code}` → signed in |
| GET | `/api/v1/accounts/2fa` | Signed in | `{enabled, required, backup_codes_left}` |
| POST | `/api/v1/accounts/2fa/setup` | Signed in | New secret + `otpauth_uri` + `qr_code` (an SVG image as a data URI, drawn on our server with `qrcode`) |
| POST | `/api/v1/accounts/2fa/confirm` | Signed in | `{code}` → on; returns backup codes |
| POST | `/api/v1/accounts/2fa/backup-codes` | Signed in | `{code}` → 10 new backup codes (old ones die) |
| POST | `/api/v1/accounts/2fa/disable` | Signed in, cafés only | `{code, password}` → off |
| GET | `/api/v1/accounts/sessions` | Signed in | Signed-in devices: site, browser, IP, when, `this_device` |
| POST | `/api/v1/accounts/sessions/{id}/revoke` | Signed in | Sign out that device |
| POST | `/api/v1/accounts/sessions/revoke-others` | Signed in | Sign out every other device |

Every change (on, off, new backup codes) is audited and emails a security alert.
Signing out a device stops its refresh token straight away; its current access token
runs out within 10 minutes.

### How it's built

- TOTP (RFC 6238): 6 digits, 30-second steps, HMAC-SHA1, written with Python's standard
  library and checked against the RFC's test vector.
- The secret is encrypted with **Fernet** (`common/crypto.py`, from the `cryptography`
  library that Google's library already depends on), using `FIELD_ENCRYPTION_KEY`.
  Production refuses to start without that key. Several keys can be listed to rotate them.

## Password security

- Hashed with **Argon2id** (the strongest option Django supports). Stored hashes start with
  `argon2$argon2id$`.
- At least **10 characters**; common passwords, all-number passwords and passwords similar to
  the person's email or name are refused.
- Tests use a fast hasher (`config/settings/test.py`) so they don't take minutes. A test checks
  that the real settings still use Argon2.

## Tests

`backend/accounts/tests/test_two_factor.py`: the RFC test vector, clock drift, the challenge
step (no tokens before the code, right/wrong code, 5 tries, once only, own site only),
codes can't be replayed, backup codes (once, alert email, hashed), the secret is encrypted,
admins blocked until it's on and can't turn it off, the setup flow, cafés turning it off,
Google sign-in asking for the code, the devices list and signing devices out, and the
Django admin needing the code.

Test staff have two-factor on by default (`StaffMembershipFactory(two_factor=False)` for one
without), and the test `login()` helper answers the code step automatically.

`backend/accounts/tests/test_passwords.py`: same reply for known and unknown emails, the bot
check, reset signing out everywhere with an alert email, once-only and tampered links, weak
passwords, reset confirming an email, Google-only users setting a first password, change
keeping this device and signing out the rest, the wrong current password (audited), and
sign-in required.

`backend/accounts/tests/test_invitations.py`: adding a café (approved, emailed, counts against
the limit), only the token's hash stored, accepting as a new person, weak passwords, once
only, expiry, own site only, existing logins needing a password or sign-in, taking back a
squatted email, staff invites (owners only, seat limit including open invites, no
duplicates), list/resend/revoke (old link dies), other wholesalers' invitations (404), and
the owner invite from `create_tenant`.

`backend/accounts/tests/test_google.py`: PKCE/state/nonce on the redirect, the verifier
matching the challenge, state must match the cookie and works once, wrong nonce, unverified
Google email, cancelling at Google, only redirecting to our sites, all four linking cases
(including taking back a squatted email), disabled accounts, the hand-off code (once, own
site only, made-up), new-device alerts, and the token audience check.

`backend/accounts/tests/test_signup.py`, `test_approvals.py`, `test_bot_protection.py`: the
full signup journey, same reply for existing emails, every bad field, breached and similar
passwords, Turnstile (pass, fail, missing, not configured, Cloudflare down), the honeypot,
rate limits, confirmation links (twice, tampered), resend, applying as an existing user,
rejected cafés can't reapply, the queue hides unconfirmed signups and other wholesalers'
cafés (404), approve/reject with emails and audit, no deciding twice, and the plan limit.

`backend/accounts/tests/test_login.py` and `test_permissions.py`: cookie flags, same answer
for wrong password and unknown email, unconfirmed and inactive users, the app header, tokens
refused on another site (access and refresh), rotation, old tokens refused, stolen-token reuse
signing out everywhere, logout, sign-out-everywhere stopping access tokens immediately,
new-device alert emails, both rate limits, and every permission class.

`backend/accounts/tests/test_models.py`: lowercase and case-insensitive emails, unusable
passwords, Argon2 and the 10-character minimum, only approved cafés can order, address/ABN/phone
checks, one membership per wholesaler, café-user/customer rules, **tenant isolation** for
customers and memberships, and the audit log.

```bash
cd backend && source .venv/bin/activate && pytest accounts
```
