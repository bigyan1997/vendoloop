# Decisions

Newest first. Each entry says what was decided and why, so we don't argue the same thing twice.

## 06/12/2026

**Unknown plan limit keys raise an error.** In `within_limit()`, a limit set to `null` means
unlimited, but a key that isn't in the plan at all raises an error.
*Why:* a typo such as `"custmers"` would otherwise quietly switch a limit off.

**GST is calculated per line, and items can be GST-free.** *Why:* a lot of basic food in
Australia (fresh bread, milk, fruit, meat) has no GST, and food wholesalers sell a mix.
The catalog will add a "GST applies" flag to each product variant.

**API versioned from day one.** All routes go through `config/api_v1.py` under `/api/v1/`.
*Why:* the café portal, admin and later the rep app all depend on the API; versioning lets us
change it later without breaking older clients.

**API on the same address as the app.** `/api/*` is forwarded to Django (Vite in dev, a Vercel
rewrite in production). *Why:* login cookies stay first-party, and the API can tell which
wholesaler a request is for from the address.

**Core B2B ordering first.** The sales module (rep app, leads) and OptimoRoute come later.
Until delivery zones exist, cutoffs come from the product, then its category, then a
wholesaler-wide default, and delivery days are a wholesaler setting.

**Stack.** Django 5.2 + Django REST Framework on Python 3.12 in a virtual environment
(`backend/.venv`); React + Vite in plain JavaScript (no TypeScript); Tailwind CSS v4;
PostgreSQL 16. Redis and Celery are added when standing orders need background jobs.

**Local ports 8001 (Django), 5174 (Vite), 5433 (Postgres).** *Why:* the defaults are used by
another project on the same machine.
