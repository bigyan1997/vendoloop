# Frontend

React + Vite in plain JavaScript, Tailwind CSS v4, react-router. One app serves every site;
the address decides what it shows.

## Which site is this?

On load the app calls `GET /api/v1/tenant-config`:

- **A wholesaler's address** (`bakehouse.vendoloop.com.au`, in dev `bakehouse.localhost:5174`):
  their ordering portal, in their brand colour (`--brand` replaces Vendoloop orange) with their
  name in the tab. Vendoloop appears only as "Powered by VENDOLOOP" (white-label rule).
- **Vendoloop's own address** (`vendoloop.com.au` or `www.`; tenant-config answers 404 with
  `code: "platform_site"`): Vendoloop's own website (`src/marketing/`).
- **A wholesaler address that doesn't exist** (any other 404): "No wholesaler at this
  address", with a link to the main site's Log in page.

The website and the portal are loaded separately (`React.lazy` in `App.jsx`): a café never
downloads the website, and a visitor to the website never downloads the portal or admin.

## Vendoloop's own website (`src/marketing/`)

| Address | Page |
|---|---|
| `/` | Homepage: hero with a product preview, "built for", **before and after** ("Still taking orders by text at 10 pm?"), **feature tabs with real screenshots** (Ordering page, Delivery days & cutoffs, Orders, Prices, Customers), 6 features, how it works, sales band, integrations, final call to action |
| `/pricing` | The three plans, add-ons, full comparison table, questions |
| `/start` | "Start free trial" form (the waitlist). `?plan=growth` picks the plan, `?demo=1` ticks "I'd like a walkthrough" |
| `/login` | "Find your ordering site": type `northside`, go to `northside.vendoloop.com.au/login`. Nothing is looked up |
| `/privacy`, `/terms` | Short notices until the real policy and terms are written |

**All the words and plan details are in `marketing/content.js`.** Things not built yet carry
`soon: true`, which shows an "On the way" tag; remove it when the feature ships. Prices and
limits there must match "Plans and prices" in [modules/marketing.md](modules/marketing.md).

**Screenshots** for the feature tabs are in `public/marketing/*.webp` (1600×1000, about
50–70 kB each). They're real screens filled with made-up demo data (Harbour Provisions and
its cafés), never a real customer's. Retake them when those screens change: load demo data
into a throwaway database, sign in, screenshot at 1280×800 (scale 1.5), resize to 1600×1000
and save as WebP. No made-up testimonials, logos or numbers.

## Folders

```
src/
  App.jsx               picks marketing site or wholesaler portal
  marketing/            Vendoloop's own website: home, pricing, start (waitlist), log in,
                        legal. content.js = all the words and plans
  portal/               the café portal: sign-in, status pages, catalogue, cart (cart.jsx),
                        my orders, one order; CustomerLayout = header with the menu + footer
  admin/                the wholesaler admin (/admin): layout, dashboard, two-factor setup.
                        Loaded only when someone opens /admin (customers never download it)
    orders/             orders by delivery day, one order (change, add, cancel, delivered)
    cafes/              café list, approval, details (helpers.js = non-UI helpers)
    catalog/            products + sizes, categories, suppliers
    pricing/            price lists, groups, café prices (ErrorAlert lives in shared.jsx)
    settings/           team, ordering & branding, landing page, my account
    pages/              the wholesaler's own pages: list + page editor (helpers.js)
    richtext/           the rich-text editor (Tiptap): RichEditor, RichTextField, photo/button pieces
  shared/
    api.js              API client (token in memory, auto refresh, upload, download)
    useApi.js           load one GET endpoint: {status, data, error, reload, setData}
    format.js           money ("$4.50"), percent, parsePrice, packText,
                        auDate/auDateTime (DD/MM/YYYY, Sydney time), cutoffText,
                        sydneyToday, shortDay/longDay/auDay (delivery dates, no time-zone shift)
    orders.js           order statuses (labels, badge colours), groupByDate, sumMoney
    auth.jsx            who is signed in: AuthProvider, useAuth(), accessFor()
    tenant.jsx          which wholesaler: TenantProvider, useTenant(), branding
    password.js         live password rules, strength score, breach check (hash prefix only)
    components/         Button, Field, NewPasswordField (ticks + strength bar), Alert,
                        Turnstile, PoweredBy, TenantMark, QtyStepper,
                        CsvImportDialog (Excel or CSV: check file → import, used by every import),
                        ui.jsx (PageHeader, Card, Badge, Dialog, ConfirmDialog, Section,
                        SelectField, TextAreaField, CheckboxField, Toggle, ...)
```

## Pages on a wholesaler's site

| Address | Who | Shows |
|---|---|---|
| `/` | Not signed in | **Landing page** (`portal/LandingPage.jsx`): their logo and name, a dark hero (headline with the last word in their brand colour, intro, **Apply** and **Customer login** buttons, the "how an order travels" loop with their real cutoff), how it works, about, delivery areas, contact, the **Apply for a trade account** form, footer with "Powered by VENDOLOOP". Words come from Admin → Landing page; blanks use standard wording or hide the section |
| `/welcome` | Anyone | The landing page, even when signed in (so the wholesaler can look at it) |
| `/pages/<address>` | Anyone | One of the wholesaler's own published pages (`portal/CustomPage.jsx`): dark title band, then its content drawn by `portal/RichText.jsx`. Drafts and unknown addresses show "Page not found" |
| `/login` | Anyone | Email + password (+ bot check), then the 6-digit code step if two-factor is on. Links to "Apply for a trade account" |
| `/` | Signed in | Depends on the person (below) |
| `/admin/...` | Owners and staff | The wholesaler admin (below). Anyone else is sent to `/` |
| `/accept-invite#token=…` | Anyone with the email | Accept an invitation: choose a password (or enter the existing one), then signed in |
| `/forgot-password`, `/reset-password#uid=…&token=…` | Anyone | Ask for a reset link; choose a new password |
| `/verify-email#token=…` | New café | Confirms the email after signup |

Tokens in email links are after `#`, so they never reach a server log.

**Site header and footer** (`portal/SiteLayout.jsx`, used by the landing page and their own
pages): their logo and name, then the published pages marked "top menu" from
`tenant-config.menu`. The first three show in the bar; the rest go under a **More** dropdown
(closes on Escape, a click elsewhere, or choosing a link). Then **Apply** and **Customer login**.
With no pages of their own, the bar links to the landing page's "How it works" and "Delivery
areas" instead. Below 1024 px it all folds into a **Menu** button. The footer lists the pages
marked "footer", the © line, their phone and "Powered by VENDOLOOP".

**Applying** (`portal/ApplyForm.jsx`) posts to `accounts/signup`: business details plus the
person's name, email and a password they choose, with the bot check and a hidden `website`
field that only bots fill in. Next the applicant confirms their email; then the application
waits in Admin → Customers → Waiting for approval. The page has no made-up stats or
testimonials. The delivery steps after cutoff carry no times, as we don't know them yet.

What `/` shows (`accessFor(me)` in `shared/auth.jsx`):

| Person | Page |
|---|---|
| Approved customer | **Ordering page** (`portal/CataloguePage.jsx`, panels in `OrderingPanels.jsx`, product views in `ProductViews.jsx`, helpers in `ordering.js`). Top to bottom: a dark **welcome band** ("Good afternoon, <business>", when the next delivery closes, what's already ordered for that day, a minimum-order bar); **Order again** (their usual products with last time's quantity, one tap to add, or "Add all"); **All products** with search and a **List / Cards** switch (list = quick order, one row per size; cards = with photos; regulars start in List, new customers in Cards, and the choice is remembered). Each size shows **their own price**, quantity deals and an "Order N days ahead" tag when it needs more notice than most. **Categories** are a tree (`catalogueTree.js`): big screens have it down the left (a branch opens when chosen or with its arrow, with product counts); smaller screens have a **Categories** button opening the same tree, and chips for the next level down. Choosing one shows only its products and its subcategories' (`?category=<id>`, with a breadcrumb; Back works); Order again shows on All products only. Big screens also have a sticky **Your order** panel on the right (items, estimated subtotal ex GST, minimum bar, "Review order and choose day"); smaller screens a bar at the bottom. Products without a photo show their initials. Totals here are estimates; the cart gets real prices from the server. Paused customers see prices but no Add buttons. Each order page also has **Order these again**, which puts its products back in the cart |
| Pending café | "Your account is waiting for approval" |
| Rejected café | "Your application wasn't approved" |
| Wholesaler owner/staff | Sent to `/admin` |
| Signed in but no account here | "No account here yet" |

Signed-in customers (and staff viewing as one) also have, in the header menu **Products · My
orders · Cart (count)**:

| Address | Shows |
|---|---|
| `/cart` | The cart: delivery day buttons (the next 12 delivery days, with what's already ordered that day), each product with a stepper, its price for that quantity and its cutoff ("order or change by …"), or **"Too late for Tue 08/12"** (struck-through price, not counted). Summary: subtotal ex GST, GST, total, the minimum ("Add $17.50 more" or "Minimum reached"), reference and note, payment terms, **Place order** (disabled until everything is fine). Prices come from `orders/quote` a moment after each change |
| `/orders` | Upcoming / Past, grouped by delivery day ("2 orders, one delivery"); orders made from a regular order carry a **Regular order** tag |
| `/regular-orders` | **Regular orders**: one card per weekday with its products and the orders already made; **Set up a regular order** (choose a day, start from the cart, search and add, quantities, reference, note), change it "every week", **Pause** / **Resume** |
| `/orders/<number>` | One order: each product with a stepper and **Save quantity** until its cutoff (then "Locked"), **Remove** (not on the last product), removed products, totals, **Order more for this day** (sets the cart to that day), same-delivery orders, and **Need to cancel?** with the wholesaler's phone and email. A regular order's delivery shows **Skip this delivery** until its first cutoff |

**These checks only choose a page. The server enforces every rule:** a pending café calling
the catalogue API directly still gets 403.

## The wholesaler admin (`/admin`)

Charcoal sidebar with the wholesaler's logo and name (white-label: Vendoloop is only the small
"Powered by" line), the page on the light canvas. On phones the sidebar folds into a top bar
with a Menu button. **Visit site** at the top of the sidebar (top of the menu on phones) opens
`/preview` in a new tab (the admin stays open): the customer catalogue (`CataloguePage
preview`) for staff only, read-only, base prices, from `GET catalog/browse/preview`. Its top
menu has Homepage (`/welcome`) and Products; customers' menu starts with Homepage too. The
landing page's menu starts with **Products** (staff: `/preview`; customers: `/`; visitors:
`/login`); staff's orange button is Back to admin. A **Website** section holds Landing page and Pages. Only screens that exist are in the menu (standing orders join when they're
built).

**Two-factor first.** If the person hasn't turned it on, `/admin` shows the setup instead
(key to type into their authenticator app + "open in app" link → 6-digit code → backup codes
shown once). The API refuses admin calls without it anyway.

| Address | Shows |
|---|---|
| `/admin` | Dashboard: **orders for today and tomorrow** (orders, customers, total ex GST), cafés waiting for approval, open invitations, plan usage (cafés, products, price lists, admin users) against the limits |
| `/admin/orders` | Orders grouped by delivery day (count, customers and total ex GST per day): **Upcoming / Today / Tomorrow / Past / All**, status filter, search (order number, customer, reference), `?customer=<id>` for one customer, **Export CSV** of what's shown. Filters are in the address, so links open the right view |
| `/admin/orders/<number>` | One order: **Change** quantity, **Remove**, **Add product** (search the catalogue; at the customer's price), flags (changed after cutoff, late removal, **Regular order**, **Under minimum**), removed products, totals, who placed it (and "Your team" when placed with View as customer), reference, note, terms, same-delivery orders, **Cancel order** (reason required, emailed) and **Mark delivered** (from the delivery day) |
| `/admin/cafes` | Customers by status, a quick search (name, contact, email, phone, suburb, postcode, ABN, reference code), a folding filter panel (state, type, price list, group, privacy group, ordering paused, last signed in), **Export CSV** of exactly what's shown, **Add a customer** |
| `/admin/cafes/<id>` | One customer: approve or decline, **View as customer**, edit details (incl. reference code and type), their latest **orders**, their **regular orders** (pause/resume), pause/resume ordering, **their own minimum order and payment terms** (empty = your defaults), privacy groups, the people who order + **Invite someone** |
| `/admin/cafe-types` | Customer types (the wholesaler's own list) |
| `/admin/privacy-groups` | Privacy groups, with how many products and customers each has |
| `/admin/products` | Products (in catalogue / archived), category and "who sees it" filters, search by name or SKU, **Import** from Excel or CSV, and **CSV export in the import format** (edit in Excel, import back) |
| `/admin/products/new` | A product and its sizes, saved together. GST must be chosen for every size (no default) |
| `/admin/products/<id>` | Edit details; sizes table with SKU, pack, base price, GST and the cutoff that applies (and where it comes from); add, edit, archive and restore sizes; **Options** (up to 3, choices typed with commas); archive or restore the product |
| `/admin/categories` | The category tree (up to 3 levels, indented), with Inside (parent), position, show/hide, an optional own cutoff, Delete (empty only) and Delete empty categories |
| `/admin/suppliers` | Suppliers with contact details, in use or not |
| `/admin/team` | Members (owner can remove anyone but themselves), open invitations (send again / cancel), **Invite staff** (owner) |
| `/admin/pages` | Their own pages: status, where each is shown, **View** (published pages, new tab), up/down to change the menu order, plan usage ("3 of 10 pages"), **New page** (hidden at the limit, with a note) |
| `/admin/pages/new`, `/admin/pages/<id>` | The page editor: title, address (filled in from the title until you change it), Draft/Published, top menu / footer, then the **rich-text editor** and an **Edit / Preview** switch. Photos can be added once the page is created. Leaving with unsaved changes asks first. Staff see it read-only |
| `/admin/landing` | The landing page's cover photo and words: small line, headline, intro, about, delivery areas (add/remove rows), phone and email, plus **View your page** (`/welcome`). Staff see it read-only |
| `/admin/settings` | Default order cutoff with a worked example; **delivery days, minimum order, payment terms, where new-order emails go and what a regular order does on a holiday**; **holidays** (add a date and name, remove); brand colour with a live preview and a contrast warning. Staff see them read-only |
| `/admin/account` | Change password, new backup codes (needs an app code), signed-in devices (sign out one or all others) |
| `/admin/pricing/cafes` | Every café with its price list and group (change them right in the table) |
| `/admin/pricing/cafes/<id>` | One café: list and group, prices just for them, and a **price check** showing the price and which of the four rules set it |
| `/admin/pricing/lists` | Price lists (in use / archived) with products priced and cafés on each |
| `/admin/pricing/lists/<id>` | The list editor: every product with base price and list price, bigger-order breaks, search/category/"on this list" filters, a save bar for unsaved changes, Excel or CSV import, rename, archive |
| `/admin/pricing/groups` | Customer groups and their % off |

**View as customer.** Each approved row in `/admin/cafes`, and the customer's page, have a
**View as customer** button. It opens `/` (the ordering site) as that customer, with a charcoal
banner across the top: "Viewing as <name> · You're <staff name> … Ends at <time>" and an
**Exit to admin** button. While viewing, `/admin` is closed (it sends you to `/`). Exit
ends the pass on the server and does a full page load back to the customer's admin page; a
full load is used so it can't race the sign-in state and nothing from the customer's view
stays in memory. The pass lives in `sessionStorage` (`vl_view_as`) and is sent as `X-View-As`
by `shared/api.js`; `shared/auth.jsx` forgets it when `/me` says it's no longer valid.

**Pictures.** `shared/components/ImageUpload.jsx` shows the current picture with
**Upload / Replace / Remove**. It does a quick type and size check in the browser to save a
wasted upload; the server checks everything again. Used for the logo (Ordering & branding),
the landing cover photo (Landing page) and product photos (product page). The products list
shows a small thumbnail. After a logo or cover change, `useTenant().update()` refreshes the
sidebar and landing page straight away.

**Rich-text editor** (`admin/richtext/`, built on the Tiptap library). Type like a document;
the toolbar has text style (normal / heading / small heading), bold, italic, underline
(Ctrl+B/I/U), bullet and numbered lists, quote, divider line, link, photo, button, undo and
redo. Two variants:

- `page` (the page editor): everything above. **Photo** uploads to the page, then shows a
  card with Description (alt text) and Caption; **Button** shows a card with its text and
  where it goes. Both cards have move up / move down / remove. New photos and buttons go
  *after* a selected card, never in place of it.
- `simple` (`RichTextField.jsx`, for product descriptions and landing "About you"): bold,
  italic, underline, lists and links only.

**Links** open a small box: a web address, email or phone (typed `instagram.com/x` becomes
`https://instagram.com/x`, an email becomes `mailto:`, a phone number `tel:`), or a page on
their site. `portal/pageLinks.js` has the same rules as the server, so a bad link is refused
straight away; pasted links that break them are dropped. Pasting from Word or a website
keeps only what's allowed (no images, colours or scripts).

The editor is about 136 KB (gzipped) and is only downloaded on screens that use it (`lazy()`
in `AdminApp.jsx` and `RichTextField.jsx`), never by customers. Everything it saves is drawn
by `portal/RichText.jsx` as React elements: never as HTML. Outside links get
`target="_blank" rel="noopener noreferrer nofollow"`.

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
