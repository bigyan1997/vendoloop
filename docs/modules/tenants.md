# `tenants`: wholesalers, plans and limits

## What it's for

A **tenant** is one wholesaler using Vendoloop, e.g. "Northside Provisions". Every café, product
and order belongs to exactly one tenant. This app stores the wholesalers and their plans,
works out which wholesaler a request is for, and answers "is this plan allowed to do X?".

## Models

### `Plan`

| Field | Meaning |
|---|---|
| `code` | Short id, e.g. `growth` |
| `name` | Shown to people, e.g. "Growth" |
| `limits` | JSON, e.g. `{"customers": 150, "products": 2000}`. `null` = unlimited |
| `features` | JSON, e.g. `{"xero": true, "custom_domain": true}` |

The migration `0002_create_growth_plan` creates the **Growth** plan (the trial plan) with these limits:
customers 150, products 2,000, price lists 10, admin users 5, sales reps 2. Starter and Pro
are added with Stripe billing in phase 3.

### `Tenant`

| Field | Meaning |
|---|---|
| `name` | Business name |
| `slug` | Subdomain: `northside` → `northside.vendoloop.com.au`. Lowercase letters, numbers, hyphens; some names are reserved (`www`, `api`, `admin`, ...) |
| `abn` | 11 digits, no spaces, checked with the ATO checksum. Optional |
| `brand_color` | Hex colour like `#2F6B3A`. Replaces Vendoloop orange in their portal |
| `logo_url` | Their logo. When empty, the portal shows their initials |
| `plan` | Which `Plan` they're on |
| `is_active` | Inactive wholesalers' sites return 404. **Nothing is ever deleted** |
| `default_cutoff_days_before` / `default_cutoff_time` | The last fallback for cutoffs (variant → category → this). Default **1 day before at 14:00** Sydney time; max 14 days |

### `TenantModel` (in `common/models.py`)

The base class for every table owned by a wholesaler. It adds `tenant`, `created_at` and
`updated_at`, and the query helper:

```python
Product.objects.for_tenant(request.tenant)   # only this wholesaler's rows
Product.objects.for_tenant(None)             # raises ValueError instead of leaking data
```

## Functions to call

**Entitlements: `tenants/entitlements.py`.** The only place that reads plan limits and features.

| Function | Returns / does |
|---|---|
| `has_feature(tenant, "xero")` | `True` only if the plan switches it on |
| `within_limit(tenant, "customers", count)` | Is `count` allowed? Pass the total **after** adding. `null` = unlimited; an unknown key raises `KeyError` (catches typos) |
| `require_feature(tenant, key)` | Raises `FeatureNotAvailable` (403 "upgrade" message) |
| `require_within_limit(tenant, key, count)` | Raises `PlanLimitReached` (403 "upgrade" message) |

Example in a future service:

```python
require_within_limit(tenant, "customers", Customer.objects.for_tenant(tenant).count() + 1)
```

Plan rules: **orders are never limited**, and going over a limit after a downgrade deletes
nothing; it only blocks adding more.

**Selectors (reads):** `get_active_tenant_by_slug(slug)`, `tenant_config(tenant)`.
**Services (writes):** `create_tenant(name=..., slug=..., plan_code="growth", abn=..., brand_color=...)`,
which validates everything before saving.

## Finding the tenant: `TenantMiddleware`

Sets `request.tenant` on every request, using the address the request was sent to:

| Address | `request.tenant` |
|---|---|
| `northside.vendoloop.com.au` (dev: `northside.localhost:5174`) | Northside |
| `vendoloop.com.au` (dev: `localhost`) | `None`: Vendoloop's own site |
| unknown or inactive subdomain, or `a.b.vendoloop.com.au` | 404 |

The platform domain comes from `PLATFORM_DOMAIN` in `.env` (`localhost` in development).

Still to do: custom domains (phase 3), and reading `X-Forwarded-Host` in production once the
Vercel rewrite exists.

## API endpoints

| Method | URL | Who | Notes |
|---|---|---|---|
| GET | `/api/v1/tenant-config` | Anyone | 404 on the root domain |
| GET | `/api/v1/tenant-settings/ordering` | Owner or staff (2FA on) | The default cutoff |
| PATCH | `/api/v1/tenant-settings/ordering` | Owner only (2FA on) | `{"default_cutoff_days_before": 1, "default_cutoff_time": "14:00"}`. Audit-logged |
| GET | `/api/v1/tenant-settings/branding` | Owner or staff (2FA on) | `{"brand_color": "#2F6B3A"}`, or `""` for Vendoloop orange |
| PATCH | `/api/v1/tenant-settings/branding` | Owner only (2FA on) | Only `#RRGGBB` is accepted. Audit-logged (`tenant.branding.updated`). Logo upload comes with Cloudinary |
| GET | `/api/v1/tenant-settings/overview` | Owner or staff (2FA on) | The admin dashboard: `plan`, `usage` (`customers`, `products`, `price_lists`, `admin_users`: `{used, limit}`, `null` = unlimited), `attention` (`pending_customers`, `open_invitations`), `customers` (pending / approved / rejected, plus `paused` = approved ones on hold), `products` (shown / hidden / archived) |

The overview gets each count from the owning module's selectors (`accounts`, `catalog`,
`pricing`), never their models.

Example (`northside.localhost:5174`):

```json
{
  "name": "Northside Provisions",
  "slug": "northside",
  "logo_url": null,
  "brand_color": "#2F6B3A",
  "plan": { "code": "growth", "name": "Growth" },
  "features": { "xero": true, "standing_orders": true, "driver_app": false }
}
```

(`features` lists every feature in the plan; shortened here.) The frontend shows features that
are `false` as locked, with an "Upgrade" prompt, rather than hiding them.

## Creating a wholesaler for local testing

```bash
cd backend && source .venv/bin/activate
python manage.py create_tenant northside "Northside Provisions" --brand-color "#2F6B3A" \
  --owner-email owner@northside.com.au --owner-name "Nadia Owner"
```

With `--owner-email` it prints a one-time link (7 days) for the owner to set their password.

Then open http://northside.localhost:5174. Wholesalers can also be edited at
http://localhost:8001/django-admin/.

## Tests

`backend/tenants/tests/`:
- **Host lookup:** subdomains, root domain, nested subdomains, unknown and inactive wholesalers.
- **`tenant-config`:** returns the right wholesaler and never another's.
- **Entitlements:** limits, unlimited, typo'd keys, the 403 errors.
- **Validators:** ABN checksum, slug rules, reserved names, colours.
- **Isolation:** `for_tenant` only returns one wholesaler's rows.

```bash
cd backend && source .venv/bin/activate && pytest tenants
```
