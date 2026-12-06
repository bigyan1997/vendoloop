# Frontend

React + Vite in plain JavaScript, Tailwind CSS v4, react-router. One app serves every site;
the address decides what it shows.

## Which site is this?

On load the app calls `GET /api/v1/tenant-config`:

- **A wholesaler's address** (`bakehouse.vendoloop.com.au`, in dev `bakehouse.localhost:5174`):
  their ordering portal, in their brand colour (`--brand` replaces Vendoloop orange) with their
  name in the tab. Vendoloop appears only as "Powered by VENDOLOOP" (white-label rule).
- **Vendoloop's own address** (404 from tenant-config): the marketing site (a placeholder for now).

## Folders

```
src/
  App.jsx               picks marketing site or wholesaler portal
  marketing/            Vendoloop's own site
  portal/               the café portal: sign-in, status pages, catalogue
  shared/
    api.js              API client (token in memory, auto refresh)
    auth.jsx            who is signed in: AuthProvider, useAuth(), accessFor()
    tenant.jsx          which wholesaler: TenantProvider, useTenant(), branding
    components/         Button, Field, Alert, Turnstile, PoweredBy, TenantMark
```

## Pages on a wholesaler's site

| Address | Who | Shows |
|---|---|---|
| `/login` | Anyone | Email + password (+ bot check), then the 6-digit code step if two-factor is on |
| `/` | Signed in | Depends on the person (below) |

What `/` shows (`accessFor(me)` in `shared/auth.jsx`):

| Person | Page |
|---|---|
| Approved café | Catalogue: categories → products → sizes, search, GST-free / + GST tags |
| Pending café | "Your account is waiting for approval" |
| Rejected café | "Your application wasn't approved" |
| Wholesaler owner/staff | Placeholder until the admin is built |
| Signed in but no account here | "No account here yet" |

**These checks only choose a page. The server enforces every rule:** a pending café calling
the catalogue API directly still gets 403.

## Signing in, and staying signed in

- **Access token: in memory only** (`shared/api.js`). It's never in localStorage or a readable
  cookie, so an injected script can't lift it from storage. It lasts 10 minutes; when a
  call gets 401, the client refreshes once and retries.
- **Refresh token: an httpOnly cookie** the browser keeps and JavaScript can't read. On page
  load `AuthProvider` calls `token/refresh`; if that works, the person carries on signed in.
- Every request sends `X-Requested-With: XMLHttpRequest`, which the cookie endpoints require
  (other sites can't add it, so they can't use our cookie).
- **Bot check:** Cloudflare Turnstile, loaded from Cloudflare (allowed by the CSP). Set
  `VITE_TURNSTILE_SITE_KEY` in production; development uses Cloudflare's public test key,
  which always passes. Each token works once, so the widget resets after every attempt.
- Error messages come from the server (`detail`); the app reacts to `code`, never to wording.

## Production (Vercel)

`frontend/vercel.json` sets the security headers (see [security.md](security.md)) and sends
every path that isn't `/api/...` to `index.html`, so `/login` works on reload.
TODO: the `/api/*` rewrite to the Django API once its Railway address exists.

## Trying it locally

Run Django (`runserver 8001`) and Vite (`npm run dev`), then open a wholesaler's address, e.g.
http://bakehouse.localhost:5174. Sign in with a café login from your local database (create one
with the invite flow or the Django admin).
