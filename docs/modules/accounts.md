# `accounts`: people, cafés and logins

## What it's for

Who can sign in, and what they can do at each wholesaler. It also holds the **café businesses**
(customers) and their approval status, and an audit log of important actions.

Built in steps. Done so far: **step 1 (models, Argon2, audit log)**.
Coming: login tokens, café signup and approval, Continue with Google, invitations, password reset.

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

### `AuditEvent` (append-only)

Who did what, when and from which IP: e.g. `customer.approved`. Written with
`accounts.audit.record("customer.approved", tenant=..., actor=..., target=..., request=...)`.
Read-only in the Django admin, even for platform staff.

## Password security

- Hashed with **Argon2id** (the strongest option Django supports). Stored hashes start with
  `argon2$argon2id$`.
- At least **10 characters**; common passwords, all-number passwords and passwords similar to
  the person's email or name are refused.
- Tests use a fast hasher (`config/settings/test.py`) so they don't take minutes. A test checks
  that the real settings still use Argon2.

## Tests

`backend/accounts/tests/test_models.py`: lowercase and case-insensitive emails, unusable
passwords, Argon2 and the 10-character minimum, only approved cafés can order, address/ABN/phone
checks, one membership per wholesaler, café-user/customer rules, **tenant isolation** for
customers and memberships, and the audit log.

```bash
cd backend && source .venv/bin/activate && pytest accounts
```
