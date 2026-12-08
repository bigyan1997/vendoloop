# Security

What protects Vendoloop, layer by layer, and what still has to be done by hand. Sign-in
security (passwords, two-factor, sessions, bot checks, rate limits, audit log) is covered in
[modules/accounts.md](modules/accounts.md); this page covers the rest.

Nothing is unbreakable. The aim is layers: make attacks hard, limit the damage if one gets
through, and notice it quickly.

## Security headers

Headers are instructions we send with every response, telling the browser what it may and
may not do with our pages.

**API and Django admin.** Django sends these (set in `config/settings/base.py`, plus
`common/security_headers.py` for the ones Django doesn't have built in):

| Header | Value | What it stops |
|---|---|---|
| `Content-Security-Policy` | API: `default-src 'none'` · admin pages: `'self'` only | Injected scripts loading or running anything (XSS) |
| `X-Frame-Options` + CSP `frame-ancestors 'none'` | `DENY` | Another site framing our pages to trick clicks (clickjacking) |
| `X-Content-Type-Options` | `nosniff` | Browser treating an upload or JSON as a script |
| `Referrer-Policy` | `same-origin` | Leaking our URLs (which can hold tokens) to other sites |
| `Cross-Origin-Opener-Policy` / `-Resource-Policy` | `same-origin` | Other sites poking at our windows or embedding our responses |
| `Permissions-Policy` | camera, microphone, location, payment... all off | A hijacked page using device features |
| `Cache-Control` (API only) | `no-store` | Prices, orders and sessions being kept in browser or proxy caches |
| `Strict-Transport-Security` (production) | 1 year, subdomains, `preload` | Anyone downgrading a connection to plain http |

**The React app** is served by Vercel, so its headers are in `frontend/vercel.json`. Its CSP
allows only our own files plus exactly what we use:

- `https://challenges.cloudflare.com`: the Turnstile bot check (script and frame)
- `https://fonts.googleapis.com` / `https://fonts.gstatic.com`: Plus Jakarta Sans
- `https://res.cloudinary.com`: product photos and logos

**Adding a new outside service** (Stripe.js, a map, analytics...) means adding its address to
that CSP, or the browser will block it. That's on purpose: nothing new gets loaded without
someone deciding it should. The dev server (`npm run dev`) doesn't send these headers, so
test with a Vercel preview deploy before going live.

Styles allow `'unsafe-inline'` because React sets `style="..."` attributes. Scripts never do.

### HSTS preload (manual, later)

Production sends `preload` in the HSTS header. That alone does nothing. Submitting the domain
at hstspreload.org makes every browser refuse plain http for `vendoloop.com.au` *and every
subdomain*, and it takes months to undo. Only submit once the domain is live and every
subdomain (including any email or marketing tools on it) works over https.

## Rate limits on and off

Every rate limit goes through `accounts/throttling.py`, which reads `RATE_LIMITS_ENABLED`:

| Where | Rate limits | Why |
|---|---|---|
| Development (`config/settings/dev.py`) | **Off** by default; `RATE_LIMITS=on` in `backend/.env` turns them on | Test sign-in and forms freely |
| Tests (`config/settings/test.py`) | On | The rate-limit tests prove the limits work |
| Production (`config/settings/prod.py`) | **Always on**, whatever the environment says | Slows password guessing and form spam |

A startup check (`common/checks.py`, `common.E001`) also stops the server if rate limits are
off while `DEBUG` is off, so a settings mistake can't ship a live site without them.

## What wholesalers type and upload

- **Rich text** (pages, product descriptions, "About you") is saved as JSON, never HTML. The
  server rebuilds it keeping only allowed pieces and checks every link (no `javascript:`,
  `data:`, `http://` or `//other-site`); the site draws it with React, so text can't become
  code even if a check were missed. See `common/richtext.py`.
- **Pictures** are opened and re-saved as WebP by Pillow (no SVG, no EXIF/GPS data, size and
  pixel limits). See `common/images.py`.
- **Imports (Excel or CSV)** refuse cells starting with `= + - @` (spreadsheet formula
  injection). Excel files are read as saved values only (formulas never run), with
  `defusedxml` blocking XML attacks and the unzipped size capped against zip bombs.
  B2B Wave exports get bigger limits (10 MB file, 200 columns, 120 MB unzipped) because of
  their HTML descriptions; the sheet is still streamed row by row, never loaded whole. Their
  HTML is stripped to plain text, never stored or shown as HTML.

## Orders

- **Prices are never taken from the browser.** The cart only holds product IDs and
  quantities; the server works out every price, GST, cutoff and the minimum, and checks it all
  again when the order is placed or changed.
- **The customer comes from the sign-in, never the request**, so nobody can order for or read
  another customer's orders (tested: another customer or wholesaler gets 404).
- **Rules live in the service layer:** delivery days, cutoffs, hidden products, the minimum,
  paused accounts, and customers not being able to cancel.
- **Rate limits:** placing orders 60 an hour per person, price checks 600 an hour.
- **Every change is audit-logged** (placed, changed, removed, added, cancelled, delivered,
  with who did it and whether it was the office).
- **Regular orders** follow the same rules: generated orders are priced and checked by the
  server, never touch a line past its cutoff, and the nightly job runs one wholesaler at a
  time. Customers only see and change their own (tested, including another wholesaler).
- **Redis is required in production** (startup check `common.E002`). Keep it private to
  Railway's network with a password in `REDIS_URL`; it holds no secrets, only queued jobs and cache.

## Vendoloop's website (waitlist form)

- Turnstile bot check (fails closed), a hidden honeypot field, the `X-Requested-With` header,
  and rate limits (10 an hour per IP, 3 an hour per email).
- The same answer whether an email is new or already on the list, so nobody can find out who
  has signed up. "Log in" on the main site redirects without a lookup, for the same reason.
- Names can't contain line breaks (they go into email subjects).
- Entries are only visible in the Django admin (platform staff, two-factor). No IP addresses
  or tracking are stored.

## Automatic checks on every push (GitHub Actions)

`.github/workflows/ci.yml` runs on every push to `main` and every pull request:

| Check | Tool | Catches |
|---|---|---|
| Lint and format | ruff, black, oxlint | Sloppy code that hides bugs |
| Missing migrations | `makemigrations --check` | A model change without its migration |
| Tests | pytest (real Postgres 16) | Broken business and security rules, tenant isolation |
| Production settings | `manage.py check --deploy` | Debug on, insecure cookies, missing HTTPS settings |
| Python security lint | bandit | Risky code patterns (shell calls, unsafe URL opens, hardcoded secrets) |
| Python packages | pip-audit | Installed packages with published vulnerabilities |
| npm packages | `npm audit` | Same for the frontend |
| Frontend build | `vite build` | A frontend that won't build |

Hardening in the workflow itself: read-only permissions; actions pinned to an exact commit
(a tag can be moved, a commit can't); `npm ci --ignore-scripts` so packages can't run code on
install; the CI secrets are throwaway values, real ones live only in Railway and Vercel.

**When bandit flags a false alarm**, mark that one line with `# nosec <rule>` and put a
`# Safe: <reason>` comment on the line above. Never switch a rule off for the whole project.

Run the same checks locally:

```bash
cd backend && source .venv/bin/activate
bandit -q -c pyproject.toml -r .
pip-audit
```

## Dependabot

`.github/dependabot.yml` checks pip and npm packages weekly (Monday, Sydney time) and the
GitHub Actions versions monthly, and opens a pull request for each update. CI runs on it;
merge only when it's green.

## To switch on in GitHub (one-off, by hand)

These are repository settings, not files, so they can't be committed. In the repo:
**Settings → Advanced Security** (called "Code security" on some accounts):

- [ ] **Dependabot alerts** and **Dependabot security updates**: on
- [ ] **Secret scanning** and **Push protection**: on (blocks a push that contains a key or token)
- [ ] **Settings → Branches → add a rule for `main`**: require the `CI` checks to pass before merging

## Still to do before launch

- Postgres row-level security as a second lock on tenant isolation
- A full security review of every module
- Encrypted, automatic database backups, with a restore that has actually been tested
- A persistent home for uploaded pictures (Railway volume or Cloudinary): Railway's normal disk is wiped on every deploy
- Trusted proxy settings for Railway/Vercel (real client IP for rate limits, `X-Forwarded-Host`)
- Turnstile production keys, Google sign-in credentials
- A real privacy policy and terms of service (checked by a lawyer) to replace the short notices on `/privacy` and `/terms`
