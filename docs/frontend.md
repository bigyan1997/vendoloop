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
  admin/                the wholesaler admin (/admin): layout, dashboard, two-factor setup
    cafes/              café list, approval, details (helpers.js = non-UI helpers)
    catalog/            products + sizes, categories, suppliers
    pricing/            price lists, groups, café prices (ErrorAlert lives in shared.jsx)
    settings/           team, ordering & branding, my account
  shared/
    api.js              API client (token in memory, auto refresh, upload, download)
    useApi.js           load one GET endpoint: {status, data, error, reload, setData}
    format.js           money ("$4.50"), percent, parsePrice, packText,
                        auDate/auDateTime (DD/MM/YYYY, Sydney time), cutoffText
    auth.jsx            who is signed in: AuthProvider, useAuth(), accessFor()
    tenant.jsx          which wholesaler: TenantProvider, useTenant(), branding
    components/         Button, Field, Alert, Turnstile, PoweredBy, TenantMark,
                        CsvImportDialog (check file → import, used by every CSV import),
                        ui.jsx (PageHeader, Card, Badge, Dialog, ConfirmDialog, Section,
                        SelectField, TextAreaField, CheckboxField, Toggle, ...)
```

## Pages on a wholesaler's site

| Address | Who | Shows |
|---|---|---|
| `/login` | Anyone | Email + password (+ bot check), then the 6-digit code step if two-factor is on |
| `/` | Signed in | Depends on the person (below) |
| `/admin/...` | Owners and staff | The wholesaler admin (below). Anyone else is sent to `/` |
| `/accept-invite#token=…` | Anyone with the email | Accept an invitation: choose a password (or enter the existing one), then signed in |
| `/forgot-password`, `/reset-password#uid=…&token=…` | Anyone | Ask for a reset link; choose a new password |
| `/verify-email#token=…` | New café | Confirms the email after signup |

Tokens in email links are after `#`, so they never reach a server log.

What `/` shows (`accessFor(me)` in `shared/auth.jsx`):

| Person | Page |
|---|---|
| Approved café | Catalogue: categories → products → sizes, **their own prices** and bigger-order deals, search, GST-free / + GST |
| Pending café | "Your account is waiting for approval" |
| Rejected café | "Your application wasn't approved" |
| Wholesaler owner/staff | Sent to `/admin` |
| Signed in but no account here | "No account here yet" |

**These checks only choose a page. The server enforces every rule:** a pending café calling
the catalogue API directly still gets 403.

## The wholesaler admin (`/admin`)

Charcoal sidebar with the wholesaler's logo and name (white-label: Vendoloop is only the small
"Powered by" line), the page on the light canvas. On phones the sidebar folds into a top bar
with a Menu button. Only screens that exist are in the menu (orders and standing orders join
when they're built).

**Two-factor first.** If the person hasn't turned it on, `/admin` shows the setup instead
(key to type into their authenticator app + "open in app" link → 6-digit code → backup codes
shown once). The API refuses admin calls without it anyway.

| Address | Shows |
|---|---|
| `/admin` | Dashboard: cafés waiting for approval, open invitations, plan usage (cafés, products, price lists, admin users) against the limits |
| `/admin/cafes` | Customers by status, a quick search (name, contact, email, phone, suburb, postcode, ABN, reference code), a folding filter panel (state, type, price list, group, privacy group, ordering paused, last signed in), **Export CSV** of exactly what's shown, **Add a customer** |
| `/admin/cafes/<id>` | One customer: approve or decline, **View as customer**, edit details (incl. reference code and type), pause/resume ordering, privacy groups, the people who order + **Invite someone** |
| `/admin/cafe-types` | Customer types (the wholesaler's own list) |
| `/admin/privacy-groups` | Privacy groups, with how many products and customers each has |
| `/admin/products` | Products (in catalogue / archived), category and "who sees it" filters, search by name or SKU, **CSV import**, and **CSV export in the import format** (edit in Excel, import back) |
| `/admin/products/new` | A product and its sizes, saved together. GST must be chosen for every size (no default) |
| `/admin/products/<id>` | Edit details; sizes table with SKU, pack, base price, GST and the cutoff that applies (and where it comes from); add, edit, archive and restore sizes; archive or restore the product |
| `/admin/categories` | Categories with position, show/hide and an optional own cutoff |
| `/admin/suppliers` | Suppliers with contact details, in use or not |
| `/admin/team` | Members (owner can remove anyone but themselves), open invitations (send again / cancel), **Invite staff** (owner) |
| `/admin/settings` | Default order cutoff with a worked example, brand colour with a live preview and a contrast warning. Staff see them read-only |
| `/admin/account` | Change password, new backup codes (needs an app code), signed-in devices (sign out one or all others) |
| `/admin/pricing/cafes` | Every café with its price list and group (change them right in the table) |
| `/admin/pricing/cafes/<id>` | One café: list and group, prices just for them, and a **price check** showing the price and which of the four rules set it |
| `/admin/pricing/lists` | Price lists (in use / archived) with products priced and cafés on each |
| `/admin/pricing/lists/<id>` | The list editor: every product with base price and list price, bigger-order breaks, search/category/"on this list" filters, a save bar for unsaved changes, CSV import, rename, archive |
| `/admin/pricing/groups` | Customer groups and their % off |

**View as customer.** Each approved row in `/admin/cafes`, and the customer's page, have a
**View as customer** button. It opens `/` (the ordering site) as that customer, with a charcoal
banner across the top: "Viewing as <name> · You're <staff name> … Ends at <time>" and an
**Exit to admin** button. While viewing, `/admin` is closed (it sends you to `/`). Exit
ends the pass on the server and does a full page load back to the customer's admin page; a
full load is used so it can't race the sign-in state and nothing from the customer's view
stays in memory. The pass lives in `sessionStorage` (`vl_view_as`) and is sent as `X-View-As`
by `shared/api.js`; `shared/auth.jsx` forgets it when `/me` says it's no longer valid.

**Wording:** the admin says "customer", never "café" (agreed 07/12/2026); routes and code
still use `cafe` internally. CSV exports are made in the browser (`shared/csv.js`), with cells
that start with `= + - @` made safe so Excel won't run them as formulas.

Hiding a button is only for clarity: the API checks every permission (owner-only actions
return 403 to staff).

Prices are only formatted in the browser, never calculated (the one exception, the price
check's "12 × $5.40" total, is done in whole cents). Plan-limit errors show as an upgrade
notice, not a failure.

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
with the invite flow or the Django admin), or as the wholesaler's owner to open `/admin`.
