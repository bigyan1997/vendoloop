# `accounts`: people, cafés and logins

## What it's for

Who can sign in, and what they can do at each wholesaler. It also holds the **café businesses**
(customers) and their approval status, and an audit log of important actions.

Built in steps. Done so far: **step 1 (models, Argon2, audit log)** and **step 2 (login, tokens, sessions)**.
Coming: café signup and approval, Continue with Google, invitations, password reset, two-factor.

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

Statuses:

| Status | Meaning | Wholesaler sees it? | Can order? |
|---|---|---|---|
| `unverified` | Applied with email + password, hasn't clicked the confirmation link | No | No |
| `pending` | Waiting for the wholesaler | Yes, in the approval queue | No |
| `approved` | Approved | Yes | **Yes** |
| `rejected` | Not approved. They can't reapply themselves | Yes | No |

`customer.can_order` is `True` only when approved.

### `Membership` (a person's access to one wholesaler)

| Field | Meaning |
|---|---|
| `user`, `tenant` | Who, and which wholesaler. **One membership per person per wholesaler** |
| `role` | `tenant_owner`, `tenant_staff` (together: "admins") or `customer_user` (café) |
| `customer` | The café they order for. Required for café users, not allowed for staff (enforced by the database) |
| `is_active` | Switch off access without deleting anything |

`sales_rep` and `driver` roles come later.

### `LoginSession` (one signed-in device)

Created at every sign-in: which user, which site, a **hash** of the browser's random device
cookie, browser (user agent), IP, and when it was last used. Refresh tokens carry its id.
Revoking it stops that device refreshing. Used for "new sign-in" alerts now, and the
signed-in devices list later.

### `AuditEvent` (append-only)

Who did what, when and from which IP: e.g. `customer.approved`. Written with
`accounts.audit.record("customer.approved", tenant=..., actor=..., target=..., request=...)`.
Read-only in the Django admin, even for platform staff.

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

## Password security

- Hashed with **Argon2id** (the strongest option Django supports). Stored hashes start with
  `argon2$argon2id$`.
- At least **10 characters**; common passwords, all-number passwords and passwords similar to
  the person's email or name are refused.
- Tests use a fast hasher (`config/settings/test.py`) so they don't take minutes. A test checks
  that the real settings still use Argon2.

## Tests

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
