# Decisions

Newest first. Each entry says what was decided and why, so we don't argue the same thing twice.

## 08/12/2026

**Categories become a tree, plus extra categories** (replaces "categories are one level",
06/12/2026). Up to 3 levels (Breads > Loaves > Sourdough), like B2B Wave, and a product can
also show in other categories (Best sellers, Dietary > Vegan) besides its main one. Names are
unique among siblings only. Cutoffs fall back variant → category → parent categories →
default. A hidden category hides everything under it; a product's visibility follows its
main category. Customers choose a category in a tree (sidebar, or a Categories button on
phones) and see only its products and its subcategories' (`?category=<id>`). Only empty
categories can be deleted. The B2B Wave import keeps their tree and extra categories (it
used to combine paths into "A – B"). *Why:* wholesalers moving from B2B Wave have hundreds of
products in nested categories; a flat list of 150 categories is unusable.

**Importing B2B Wave exports.** Products → Import takes B2B Wave's own export as it is, so a
wholesaler moving over doesn't have to rearrange 40+ columns. Agreed: two-level categories
become one ("Cookies & Biscuits – Biscuits"); only the first price column is used (other
price lists are set up here); switched-off products are left out unless asked; private
products come in hidden; a repeated SKU keeps the active row; a repeated name gets its SKU
added. *Why:* the export converts into our own import rows, so there's one set of checks
and one preview, not a second importer to keep safe.

**Admin product list: one query, not one per product.** Found importing ~1,000 products (999
queries, 1.4 s → 3 queries, 0.6 s). A test caps the query count.

**Product options, like B2B Wave.** One product; the customer picks an option ("Cut: Uncut /
Thin 14mm") before adding it. Every option must be chosen and the price doesn't change: a
size with its own price stays a variant. Options live on the product as JSON (no extra
tables); the choice is copied onto order lines and regular-order lines, and different choices
are separate lines. *Why:* wholesalers coming from B2B Wave use options for cut, bread type
and similar, and the production team needs to know how many to slice.

**Regular orders (standing orders).** Agreed rules: below the minimum, the order is still
made and flagged to the office (missing a regular delivery is worse than a small order);
pausing cancels upcoming orders that haven't reached a cutoff and resuming makes them again;
customers can skip one week until its first cutoff; no email for each generated order (only
when products had to be left out); on screen it's called "Regular order". Orders are made
14 days ahead so customers can see and change them like any order.

**Celery + Redis added** for the nightly job and the 5-minute lock job, as planned. Redis is
also the cache when `REDIS_URL` is set. Locally Redis runs on port 6380 (6379 is used by
another project).

**Holidays live in `tenants`**, next to delivery days, because both normal ordering and
regular orders use them. The wholesaler chooses to skip a holiday delivery or move it to the
next delivery day.

**`orders` tells `standing` about cancellations with a Django signal**
(`orders.signals.order_cancelled`), so `orders` never imports `standing` and the modules
don't depend on each other in a circle.

**Imports take Excel (.xlsx) as well as CSV.** Wholesalers keep their lists in Excel, and
saving as CSV is where things go wrong (codes lose leading zeros, accents garble). New
libraries: `openpyxl` (reads and writes .xlsx; already planned for the inbox) and
`defusedxml` (openpyxl uses it to block XML attacks). Templates download as Excel by
default. Exports stay CSV for now: they open fine in Excel, and an Excel export from the
browser would need another library. Old .xls files aren't read: they're rare, and reading
them needs yet another library.

**Rate limits off in development only.** Testing sign-in and forms kept hitting the limits.
They're now off in development, on in tests, and forced on in production, with a startup
check that refuses to run a non-debug server without them.

**Live password ticks check breaches in the browser.** The browser sends only the first 5
characters of the password's SHA-1 hash and compares the answer itself (the same
k-anonymity method Have I Been Pwned uses). *Why:* people see "this password has leaked"
while typing instead of after sending the form, and the password never leaves their device
for this check.

**Wording: "customers", not "cafés" (owner's request).** Wholesalers supply cafés,
restaurants, hotels, caterers and more, so the website and emails say "customers". Where the
kind of business matters we list several ("cafés, restaurants, hotels and caterers"), and
examples aren't tied to one trade (not only bakeries). The code still says `cafe`/`Customer`
in places; that's internal and not shown to anyone.

**Homepage: ideas from B2B Wave's site, not its look.** The owner liked b2bwave.com. We
took its patterns (feature tabs with real screenshots, a before/after comparison, plain
everyday wording) and kept Vendoloop's own charcoal and orange design, logo and delivery-loop
motif. *Why:* B2B Wave is the competitor we position against; copying its look, pictures or
words would make us look like a clone and could be a legal problem. Its stats, review badges,
customer logos and quotes are left out until we have real ones.

**No separate Vendoloop admin app yet; "Set up account" lives in the Django admin.** The
Django admin (platform staff, two-factor) is enough while there are few wholesalers and one
or two of us. A waitlist entry becomes a wholesaler with one button. *Why:* a custom admin
would be the most powerful part of the system and a lot to build and secure; it becomes worth
it with Stripe billing (plans, trials, failed payments), a support person, or "view as
wholesaler".

**"Visit site" in the wholesaler admin opens `/welcome` in a new tab.** *Why:* `/` sends a
signed-in owner back to the admin, and a new tab keeps their work open.

**Vendoloop's website: a waitlist, not instant sign-up (agreed with the owner).** "Start free
trial" and "Book a demo" save a waitlist entry and email the team; the team creates each
account by hand. *Why:* self-serve sign-up needs Stripe billing (phase 3), and early on we
want to choose who gets in and set each wholesaler up properly.

**Honest marketing.** Features and integrations that aren't built yet show an "On the way"
tag (`soon: true` in `marketing/content.js`). No made-up testimonials, logos or numbers. The
hero and sales-band pictures are drawn illustrations of the product, not customer data.

**`www.` is the main site, and the root's `tenant-config` 404 carries `code: "platform_site"`.**
*Why:* without the code, a mistyped wholesaler address (`nosuch.vendoloop.com.au`) showed
Vendoloop's homepage, which is confusing; now it says "No wholesaler at this address".

**"Log in" on the main site only redirects.** It turns `northside` into
`northside.vendoloop.com.au/login` without asking the server. *Why:* a lookup would let anyone
check which wholesalers use Vendoloop.

## 07/12/2026

**Orders: the rules (agreed with the owner).**
- Delivery days are a wholesaler setting, **Monday to Friday by default**.
- A customer can place **several orders for the same delivery day**; they're linked by the day
  (shown together, delivered together, counted together for the minimum).
- Statuses: **Submitted → Locked → Delivered**, plus **Cancelled**.
- Order numbers start at **1001 for each wholesaler**.
- **Customers can't cancel**: they contact the wholesaler. They can change or remove products
  until each product's cutoff, but not remove the last one.
- **Minimum order per delivery day, ex GST**, off by default; the wholesaler can give one
  customer their own minimum (or none). A top-up order counts with the day's other orders.
- **Payment on account** with terms in days (default 14, per-customer override); card later.

*Why per day:* the minimum exists to make a delivery worth the trip, and one trip carries all
of a customer's orders for that day.

**Changing a quantity prices the line again at today's price for the new quantity.**
*Why:* quantity breaks (10+ for $5.40) must follow the quantity; keeping the old price would
under- or over-charge. The price is still a copy on the line, so list changes after that don't
touch it.

**The cart lives in the browser, not the database.** Only product IDs, quantities and the
day are stored (per person and customer); every price comes from the server (`quote`), and the
order is checked again in full when placed. *Why:* no half-finished carts to store or clean
up, and nothing in the browser can change a price. Standing orders (phase 1, next) are where
saved, repeating orders live.

**"Locked" is worked out from the cutoff until the standing-orders job exists.** An order shows
as Locked once its first product's cutoff passes. *Why:* no background jobs yet (Celery comes
with standing orders); the rule is the same either way.

**The admin is downloaded only by the wholesaler's team.** The customer site loads the admin
screens on demand (106 kB instead of 148 kB compressed). *Why:* cafés often order on phones.

**Rich-text editor (Tiptap, approved) for pages, product descriptions and "About you".**
Wholesalers write like in a document instead of filling in blocks. Added `@tiptap/react`,
`@tiptap/pm`, `@tiptap/starter-kit` and `@tiptap/extensions` (all MIT, pinned to exact
versions). *Why Tiptap:* widely used, free core, and it saves a **JSON document** we can
check strictly, instead of HTML. *Why not HTML:* HTML from users is the easiest way to get
script injection; the server rebuilds the JSON keeping only allowed pieces
(`common/richtext.py`), and React draws it, so text can never become code. The editor is
loaded only on the screens that use it.

**Links in rich text:** `https://` websites, email and phone links, and pages on the
wholesaler's own site. No `http://`, `javascript:`, `data:` or other kinds. Outside links open
in a new tab with `nofollow`. Buttons still only go to the wholesaler's own site.

**Products keep a plain-text copy of the formatted description.** *Why:* search, the card
preview and CSV export/import need plain text. A CSV import only replaces the formatted
description when the words changed, so exporting, editing prices in Excel and importing
again doesn't wipe the formatting.

**Wholesalers can make their own website pages, limited by plan.** Starter 3, Growth 10,
Pro unlimited; drafts count. *Why:* wholesalers without a website need About us, delivery and
FAQ pages next to the landing page; a limit keeps Starter simple and gives a reason to
upgrade, without charging per page. Pages are checked rich text (first blocks, now the
editor above), not free HTML. *Why:* HTML from users is the easiest way to get script
injection or a broken layout on a site our customers trust. Buttons can only go to Apply, Log
in, the landing page or another of their pages, so a page can't send customers to a
look-alike site. More than three pages in the top menu fold under **More**.

**Uploads are stored locally for now; Cloudinary is optional.** Logos, landing cover photos and
product photos (one per product for now) are saved through Django's file storage on the server's
disk, served under `/api/media/`. *Why:* no outside account is needed to build and test, and
moving to a Railway volume or Cloudinary later is a settings change. **Before launch** one of
those must be set up, because Railway's normal disk is wiped on every deploy. Added the
**Pillow** library (approved) to check and re-save every image safely (`common/images.py`).

**Wholesaler landing page brought forward from phase 2.** The front page of a wholesaler's
site is now a landing page for visitors, with the "Apply for a trade account" form, instead
of a bare sign-in box. *Why:* it's the first thing a new customer sees. The words live on the
wholesaler (`landing_*`), are edited in Admin → Landing page, and fall back to standard
wording. The form uses the existing sign-up (choose a password → confirm email → wholesaler
approves). Delivery areas are typed in until real delivery zones exist. The cover photo is uploaded
(see the uploads decision above).

**Staff can "view as customer" to see the site as a customer does and order for them.** It's a
one-hour pass tied to the staff member (not a login as the customer). *Why:* customers phone
or text orders in, and staff should see exactly the prices and products that customer gets,
without ever knowing their password. Recorded in the audit log, and orders will record who
placed them (customer, or the staff member's name). The customer's order email stays the same.
Same rules as the customer: no cutoff bypass. Sales reps get it in phase 4.

**Customers never need two-factor; wholesaler owners and staff always do.** (Already how it
works; confirmed.)

**Passwords: nobody but the person ever knows them.** Customers choose their own (sign-up, or
the link in an invitation). Forgotten passwords: customers can reset it themselves *and* the
wholesaler can click "Send password reset link" on the customer's page when someone phones.
We don't email passwords or let staff set them. *Why:* an emailed password stays readable in
an inbox, and if staff knew passwords nobody could prove who placed an order.

**Adding a customer emails the invitation by default, with a checkbox to skip it** and invite
later.

**Orders, agreed ahead of the orders plan:**
- Every order records who placed it: the customer's person, or the staff member's name when
  the team orders for them.
- The admin can "view as" a customer from the customer list (a banner says so) and order on
  their behalf. It is not a login as the customer: the staff member keeps their own identity,
  every action is stamped and audit-logged, and they can't touch the customer's password,
  two-factor or devices. Sales reps get this too once the sales module exists.
- **Cutoffs apply to staff exactly as to customers.** No override.
- The customer gets the normal order email, with no mention of who placed it.

**New dependency: `qrcode` (8.2, BSD, pure Python, no sub-dependencies)** for the two-factor
setup QR code. *Why:* scanning is how most people add an authenticator account. It's drawn on
our server as an SVG image, so the secret is never sent to an outside QR service, and shown in
an `<img>` (a `data:` image can't run scripts; the CSP already allows `data:` images).

**Say "customer", not "café", on screen.** Wholesalers also sell to restaurants, hotels and
caterers. Code and URLs keep `cafe` for now; only the words people read changed.

**Customer details agreed:** reference code optional but unique per wholesaler (ignoring case);
customer types are each wholesaler's own list; "ordering paused" lets the customer still sign in
and browse but not order, enforced by `accounts.services.ensure_can_place_orders` (the orders
module must call it).

**Privacy groups restrict only the products you mark.** Unmarked products are seen by everyone;
a marked product only by customers in one of its groups. *Why:* the safe default for a
wholesaler starting out is "everyone sees everything", with exceptions opt-in.

**Customer and product exports are made in the browser** from the rows on screen. *Why:* the
data is already there, the export matches the filters exactly, and no new endpoint is needed.
The product export uses the import columns so it can round-trip.

**The full wholesaler admin before orders.** Dashboard, cafés, catalogue, team, settings and
account screens are built on the APIs that already exist; orders and standing orders are left
out until those modules are built (each gets its own plan). *Why:* a wholesaler can now set
up everything a café needs to order without the Django admin.

**Removing a team member switches the membership off; it isn't deleted.** *Why:* audit history
keeps pointing at the right person, the person keeps their login for other wholesalers, and
inviting them back simply switches it on again.

**Staff can see settings but only the owner changes them** (team, default cutoff, brand
colour). The screens show this, and the API enforces it. *Why:* these change things for every
café at once.

**The brand colour screen warns, but doesn't block, when white text on the colour is below
4.5:1 contrast.** *Why:* it's the wholesaler's brand; we explain the problem instead of
refusing their colour.

**Pricing rules (agreed before building).**
- **First match wins, nothing stacks:** a café's own price, then its price list (biggest
  quantity break reached), then its group discount, then the base price.
- **Price lists hold fixed prices only**, not "% off". Groups are the % tool.
- **A café's own price is flat:** no quantity breaks.
- **Order quantities are whole numbers** (3 × "Case of 6"), so `min_qty` is too.
- **No start/end dates on prices yet** (e.g. a summer special). Later, if wholesalers ask.
- **Archived lists are ignored:** cafés on one fall back to their group, then the base price.

**Which list and group a café is on lives in `pricing` (`CustomerPricing`), not as columns on
`accounts.Customer`.** *Why:* the module rule says apps don't write each other's models; this
keeps everything about prices in one module.

**No price cache until Redis.** The project brief asks for a Redis cache of `get_price()`; Redis comes
with standing orders. A price is 3 small indexed queries, and the café catalogue prices every
product in 3 queries in total, so it isn't needed yet. `TODO(standing)` marks the spot.

**CSV file reading moved to `common/csv_files.py`.** Products and price lists share the same
safety rules (size, encoding, formula cells) instead of two copies that could drift apart.

**The wholesaler admin starts with pricing.** `/admin` has a charcoal sidebar with the
wholesaler's own logo (white-label), and lists only screens that exist. Owners and staff who
haven't turned on two-factor sign-in are taken to set it up first, since the API refuses admin
calls without it. The setup screen shows the key to type in and an "open in app" link;
**a QR code needs a small library, to be agreed** (`TODO(phase1)`).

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
