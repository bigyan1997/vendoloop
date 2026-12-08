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
customers 150, products 2,000, price lists 10, admin users 5, sales reps 2, and (from
`pages.0002_plan_page_limits`) pages 10. Starter and Pro are added with Stripe billing in
phase 3; their page limits are Starter 3, Pro unlimited.

### `Tenant`

| Field | Meaning |
|---|---|
| `name` | Business name |
| `slug` | Subdomain: `northside` → `northside.vendoloop.com.au`. Lowercase letters, numbers, hyphens; some names are reserved (`www`, `api`, `admin`, ...) |
| `abn` | 11 digits, no spaces, checked with the ATO checksum. Optional |
| `brand_color` | Hex colour like `#2F6B3A`. Replaces Vendoloop orange in their portal |
| `logo_url` | An outside logo address. When there's no logo at all, the portal shows their initials |
| `logo` | Uploaded logo (WebP, at most 512 px). Wins over `logo_url`. `tenant-config`'s `logo_url` is whichever is in use |
| `landing_cover` | Uploaded cover photo for the landing page (WebP, at most 2400 px). Public as `landing.cover_url` |
| `plan` | Which `Plan` they're on |
| `is_active` | Inactive wholesalers' sites return 404. **Nothing is ever deleted** |
| `default_cutoff_days_before` / `default_cutoff_time` | The last fallback for cutoffs (variant → category → this). Default **1 day before at 14:00** Sydney time; max 14 days |
| `landing_eyebrow`, `landing_headline`, `landing_intro` | Words on the public landing page (80 / 100 / 400 characters). All optional: blank uses standard wording. Plain text only, never rendered as HTML |
| `landing_about` | "About you" as formatted text (rich-text JSON, `simple` profile: paragraphs, lists, bold, italic, underline, links; 3,000 characters; see [common.md](common.md)). Empty hides the section. Plain text was converted by migration `0006_landing_about_rich_text` |
| `landing_delivery_areas` | `[{"area": "Inner West", "days": "Mon – Sat"}]`, up to 20 rows of exactly those two keys (each up to 80 characters, area required). Typed in until real delivery zones exist (phase 2) |
| `landing_phone`, `landing_email` | Contact details shown on the landing page. Optional |
| `delivery_weekdays` | Days they deliver, `0` = Monday ... `6` = Sunday. Default Monday to Friday. At least one |
| `minimum_order` | Smallest order per customer per delivery day, ex GST. `0` = none (default) |
| `payment_terms_days` | Invoice terms for orders on account, 0 to 90 days. Default 14 |
| `orders_email` | Where "New order" emails go. Empty = the owner and staff |
| `holiday_rule` | What happens to a regular order that falls on a holiday: `skip` (default) or `next_day` (moved to the next delivery day) |
| `next_order_number` | The next order number (starts at 1001). Only `services.take_order_number()` changes it, with the row locked |

### `TenantHoliday`

`date` + optional `name` (80 characters), unique per wholesaler, up to 200. No orders can be
placed for a holiday (it disappears from the delivery days), and regular orders follow
`holiday_rule`. Selectors: `holiday_dates(tenant, start, end)`, `holidays_for_admin(tenant)`.
Services: `add_holiday`, `remove_holiday`.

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
| GET | `/api/v1/tenant-config` | Anyone | 404 on the root domain. Also returns `default_cutoff {days_before, time}`, `delivery_weekdays`, `landing {eyebrow, headline, intro, about, delivery_areas, phone, email, cover_url}` and `menu` (published pages for the top menu and footer, see [pages.md](pages.md)), which are public on purpose (the site shows them) |
| POST, DELETE | `/api/v1/tenant-settings/logo` | Owner only (2FA on, 30 an hour) | POST a file in form field `file` (JPG, PNG or WebP, up to 2 MB); DELETE goes back to initials. Returns `{logo_url}`. Audit-logged (`tenant.logo.updated` / `removed`) |
| POST, DELETE | `/api/v1/tenant-settings/cover` | Owner only (2FA on, 30 an hour) | Same for the landing cover photo (up to 5 MB). Returns `{cover_url}` |
| GET | `/api/v1/tenant-settings/landing` | Owner or staff (2FA on) | The landing page fields (`landing_*`) |
| PATCH | `/api/v1/tenant-settings/landing` | Owner only (2FA on) | Any of the `landing_*` fields. Text is trimmed; delivery-area rows left completely empty are dropped. Audit-logged (`tenant.landing.updated`, with which fields changed) |
| GET | `/api/v1/tenant-settings/ordering` | Owner or staff (2FA on) | The default cutoff, `delivery_weekdays`, `minimum_order`, `payment_terms_days`, `orders_email`, `holiday_rule` |
| PATCH | `/api/v1/tenant-settings/ordering` | Owner only (2FA on) | Any of those, e.g. `{"default_cutoff_days_before": 1, "default_cutoff_time": "14:00", "delivery_weekdays": [0, 2, 4], "minimum_order": "80.00"}`. Delivery days are saved sorted. Audit-logged |
| GET, POST | `/api/v1/tenant-settings/holidays` | GET owner or staff, POST owner only (2FA on) | `[{id, date, name}]` / add `{date, name}`. A date already there returns `holiday_exists`. Audit-logged |
| DELETE | `/api/v1/tenant-settings/holidays/{id}` | Owner only (2FA on) | Remove one. Audit-logged |
| GET | `/api/v1/tenant-settings/branding` | Owner or staff (2FA on) | `{"brand_color": "#2F6B3A"}`, or `""` for Vendoloop orange |
| PATCH | `/api/v1/tenant-settings/branding` | Owner only (2FA on) | Only `#RRGGBB` is accepted. Audit-logged (`tenant.branding.updated`). Logo upload comes with Cloudinary |
| GET | `/api/v1/tenant-settings/overview` | Owner or staff (2FA on) | The admin dashboard: `plan`, `usage` (`customers`, `products`, `price_lists`, `admin_users`, `pages`: `{used, limit}`, `null` = unlimited), `attention` (`pending_customers`, `open_invitations`), `customers` (pending / approved / rejected, plus `paused` = approved ones on hold), `products` (shown / hidden / archived) |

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
