# Architecture

## One codebase, split by business area

Vendoloop is a **modular monolith**: one Django project and one Postgres database, split into
apps by business area (`tenants`, `catalog`, `pricing`, `orders`, ...). There are no microservices.

Rules between apps:

- Each app exposes `services.py` (actions that write) and `selectors.py` (reads).
- Other apps call those functions. They don't query another app's models directly
  (ForeignKeys between models are fine).
- Views stay thin: check the input, call a service, return the result.
- Services raise **domain errors** such as `PlanLimitReached`. One handler turns them into
  JSON errors (see [modules/common.md](modules/common.md)).

## Folders

```
backend/
  config/           settings (base / dev / prod), urls.py, api_v1.py
  common/           shared helpers: money, Sydney time, domain errors
  tenants/          wholesalers, plans, host lookup middleware
  accounts/         people (User), cafés (Customer), Membership + roles, audit log
  catalog/          suppliers, categories, products, variants (SKU, price, GST), Excel/CSV import
  pricing/          price lists + quantity breaks, groups, prices for one café, get_price()
  orders/           cart, checkout, orders, the cutoff lock job
  standing/         regular orders: weekly template, nightly generation, pause, skip
frontend/
  src/              React (JavaScript) + Tailwind
docs/               these notes
```

## API versioning

Every API route lives under `/api/v1/`. The only place routes are added is
`backend/config/api_v1.py`, which is mounted at `/api/v1/` in `config/urls.py`. A test checks
that unversioned paths such as `/api/health` return 404.

If we ever need a breaking change, we copy `api_v1.py` to `api_v2.py` and mount it at `/api/v2/`.
Older clients keep using v1.

| Endpoint | What it does |
|---|---|
| `GET /api/v1/health` | Checks the API and database are up |
| `GET /api/v1/tenant-config` | Branding and plan features for the current wholesaler |
| `/api/v1/accounts/...` | Sign in, tokens, signup, approvals (see [modules/accounts.md](modules/accounts.md)) |

Every endpoint needs a signed-in user unless it says otherwise (DRF default `IsAuthenticated`).

## How a request finds its wholesaler

Each wholesaler (a **tenant**) has a subdomain, e.g. `acme.vendoloop.com.au`.

1. The browser loads the React app from that address.
2. The app calls `/api/...` **on the same address**. In development Vite forwards it to Django;
   in production a Vercel rewrite forwards it to Railway. Keeping one address means login
   cookies stay first-party and the API can tell which wholesaler is being used.
3. `TenantMiddleware` reads the host and sets `request.tenant`:
   - `acme.<platform domain>` → the tenant with slug `acme`
   - the platform domain itself → no tenant (Vendoloop's own marketing site)
   - an unknown or inactive subdomain → 404

In development the platform domain is `localhost`, so `http://acme.localhost:5174` is
wholesaler "acme" (Chrome and Firefox send `*.localhost` to your own machine automatically).

## Data isolation between wholesalers

All wholesalers share one database. Every table that belongs to a wholesaler inherits
`TenantModel`, which adds a `tenant` column. **Every query must filter by tenant**:
`Model.objects.for_tenant(request.tenant)`. Calling it without a tenant raises an error
instead of quietly returning everyone's data. Each module has a test proving that one
wholesaler can't see another's rows.

## Time and money

- The database stores UTC. Business rules use **Sydney time** via `common/time.py`.
- Money is `Decimal`, never float. Prices are ex GST; GST is calculated per line in
  `common/money.py`, and GST-free items are supported.

## Background jobs

Celery runs jobs outside web requests, with Redis as the message queue (and the cache). The
worker and the scheduler (beat) are separate processes from the same code. Schedules are in
Sydney time (`CELERY_BEAT_SCHEDULE` in `config/settings/base.py`):

| Job | When |
|---|---|
| Make regular orders for the next 14 days (`standing`) | 1:00 am |
| Save "locked" on orders past their first cutoff (`orders`) | Every 5 minutes |

Jobs go wholesaler by wholesaler and only touch that wholesaler's data. Production refuses to
start without `REDIS_URL` (startup check `common.E002`). Tests run jobs straight away, with no Redis.

