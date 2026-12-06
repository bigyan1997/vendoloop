# Decisions

Newest first. Each entry says what was decided and why, so we don't argue the same thing twice.

## 06/12/2026

**First screens before pricing, with react-router.** The café sign-in and catalogue were
brought forward so the product can be tried in a browser. react-router (the standard React
router, already planned) is the only new library. Data loading uses plain `fetch` for now;
React Query comes when screens need caching and refetching.

**The access token is kept in memory, never in browser storage.** *Why:* anything in
localStorage can be read by an injected script. The cost is a quick refresh call on each page
load, using the httpOnly refresh cookie.

**Catalog rules (agreed before building).**
- The plan's "products" limit counts **products**, not variants: "Sourdough" in 3 sizes is 1.
  Archived products don't count.
- **"GST applies" has no default.** Admins choose yes or no for each variant; the CSV must
  have a `gst` column. *Why:* a wrong guess means wrong tax on every invoice.
- **Categories are one level** (no sub-categories) for now.
- **One supplier per product, optional** (some wholesalers make things themselves).
- **A wholesaler-wide default cutoff, 1 day before at 2:00 pm Sydney time**, used when
  neither the variant nor its category sets one.
- **Archive, never delete.** Orders will point at products and variants. SKUs stay unique
  even after archiving, so an old order's SKU always means one thing.
- **CSV import is all or nothing**, with a preview first. Columns left out of the file aren't
  touched; cells starting with `= + - @` are refused (CSV injection).
- **Product images must be on Cloudinary**, matching the app's Content-Security-Policy.

**Security checks run on every push, and headers lock down the browser.** Added `bandit` and
`pip-audit` as development-only tools (they're never installed in production) and a GitHub
Actions workflow that runs them alongside tests, lint, `npm audit` and Django's deploy check.
*Why:* checks that run by themselves catch what a solo developer forgets, and known-vulnerable
packages are one of the most common ways in. See [security.md](security.md).

**The app's CSP only allows the outside services we use** (Turnstile, Google Fonts,
Cloudinary). *Why:* an injected script can't load anything from an attacker's server. The cost
is that each new outside service has to be added on purpose.

**Two-factor required for wholesaler admins and platform staff, optional for cafés.**
Built with the standard library (TOTP) plus the `cryptography` library that `google-auth`
already brings in, to encrypt the secrets. *Why:* an admin account can see every café's
prices and orders; a stolen password alone shouldn't be enough.

**Audit entries for failures are written outside the transaction.** Twice now a "failed"
audit entry (stolen-token sign-out in step 2, wrong current password in step 6) was rolled back
together with the error that followed. *Rule:* record failures, and anything that must
survive a refused request, before or outside the `transaction.atomic` block, and test it.

**Google sign-in through one central address, no extra library.** Google won't accept
wildcard subdomains, so all wholesalers' sites go through `vendoloop.com.au` and hand back
with a 60-second one-time code. Google's own `google-auth` checks the identity token; a few
lines of standard-library code fetch Google's keys instead of adding `requests`.

**An unconfirmed signup loses to the real owner.** If someone signs up with an email but never
confirms it, and the real owner later uses Google with that email, the unconfirmed password is
removed and every session signed out. *Why:* otherwise anyone could pre-register a café's
email and keep a way in.

**Bot protection fails closed; breach check fails open.** If Cloudflare Turnstile can't be
checked, the request is refused. If Have I Been Pwned is down, the password is allowed (the
other password rules still apply). *Why:* a bot getting through is worse than a short outage
of our forms; but an outside password service shouldn't be able to stop all signups.

**Another wholesaler's records return 404, not 403.** *Why:* a 403 would confirm the record
exists, letting someone probe IDs.

**Stolen-token detection.** Refresh tokens rotate on every use. A cancelled one showing up
again more than 30 seconds later signs the person out everywhere. *Why:* a copied refresh
token is the main way a session gets hijacked; the 30-second grace avoids punishing two tabs
refreshing at the same moment.

**Rate-limit counters in Postgres for now.** Django's database cache instead of Redis.
*Why:* works across several server processes without adding Redis before standing orders.

**Café signup needs the wholesaler's approval.** A café signs up on the wholesaler's site
(business name, ABN, contact name, phone, email, password, delivery address; nothing optional)
or with Google. It can sign in straight away but sees only a "pending" screen: no products or
prices until approved. The wholesaler can also add a café directly and invite it (approved
straight away). A rejected café can't reapply by itself.
*Why:* wholesale prices are private and each wholesaler decides who it trades with.

**One login per person, a membership per wholesaler.** *Why:* cafés often buy from several
suppliers; one email shouldn't mean several passwords. Each wholesaler still approves separately
and can't see the other's data.

**Security choices for logins.** Argon2id passwords (min 10 characters); email confirmation for
email signups; 10-minute access tokens in memory and rotating refresh tokens in an httpOnly,
Secure, SameSite=Strict cookie; tokens locked to one wholesaler's site; signing out everywhere
on password change; rate limits; the same reply whether or not an email has an account;
an audit log. Libraries: djangorestframework-simplejwt, argon2-cffi, google-auth.
*Why:* wholesalers trust us with every café's prices and orders.

**Local database reset for the custom user model.** Django can't switch user models after the
first migration, so the local database was wiped once (no production data existed).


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
