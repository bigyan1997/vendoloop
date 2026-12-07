# Vendoloop: what's built and how to use it

A walkthrough of every feature that works today, in the order you'd show it. Addresses are
for local development (`<slug>` is a wholesaler's subdomain, e.g. `northside`).

**Built:** the wholesaler's admin (customers, products, prices, website, team, settings) and
the customer side (landing page, applying, signing in, catalogue with their own prices).
**Not built yet:** ordering (cart, checkout, orders), standing orders and cutoff locks, emails
for orders, the marketing site, billing. See "What's next" at the end.

## Before you start

1. Database: `docker start vendoloop-db` (if it isn't running).
2. Terminal 1: `cd backend && source .venv/bin/activate && python manage.py runserver 8001`
3. Terminal 2: `cd frontend && npm run dev`
4. A wholesaler to try it with (once):
   `python manage.py create_tenant northside "Northside Provisions" --owner-email you@example.com --owner-name "Your Name"`
   It prints a one-time link: open it, choose a password.

**Emails in development** (invitations, "confirm your email", password resets) aren't sent:
they're printed in Terminal 1. Copy the link from there.

## 1. Signing in as the wholesaler

1. Open `http://<slug>.localhost:5174/login` and sign in.
2. The first time, the admin asks you to **turn on two-factor**: add the key (or scan the QR
   code) in an authenticator app (Google Authenticator, 1Password...), type the 6-digit code,
   then **save the backup codes** somewhere safe. Owners and staff always need two-factor;
   customers never do.
3. You land on the **Dashboard**: customers waiting for approval, open invitations, and plan
   usage (customers, products, price lists, admin users, pages) against your plan's limits.

## 2. Customers (Admin → Customers)

- **Add a customer**: business details, contact, and (ticked by default) an emailed
  invitation so they choose their own password. Nobody but them ever knows it.
- **Waiting for approval**: people who applied from your landing page. Open one and
  **Approve** or **Decline**.
- **Search and filter**: name, contact, email, phone, suburb, postcode, ABN, reference code;
  filters for state, type, price list, group, privacy group, on hold, last signed in.
  **Export CSV** downloads exactly what's shown.
- **A customer's page**: edit details (incl. your own reference code and customer type),
  **pause ordering** with a note (the note shows who wrote it and when), privacy groups, the
  people who order for them (**Invite someone**), and **Send password reset link** for when
  someone phones in.
- **View as customer** (on approved rows and the customer's page): opens the ordering site
  exactly as that customer sees it, their prices and products, with a banner "Viewing as …"
  and **Exit to admin**. It lasts an hour and is recorded in the audit log.
- **Customer types** (Admin → Customer types): your own list, e.g. Café, Hotel, Coffee cart.

## 3. Products (Admin → Products, Categories, Suppliers, Privacy groups)

- **Categories**: order, show/hide, and an optional own order cutoff.
- **Suppliers**: who makes what (for production lists later). Never shown to customers.
- **New product**: name, **description**, category, supplier, and at least one **size**
  (SKU, unit, pack size, base price ex GST, GST yes/no: you must choose; there's no default).
- **Description editor**: type like a document. Bold, italic, underline (Ctrl+B / I / U),
  bullet and numbered lists, and links (website, email, phone, or one of your pages). Good for
  ingredients, allergens and storage. Customers see two lines on the card and **More details**
  for the full, formatted text.
- **Photo**: upload a JPG, PNG or WebP (up to 5 MB). It's checked and re-saved safely.
- **Sizes**: add, edit, archive, restore. Each shows which cutoff applies and why (its own,
  the category's, or your default).
- **Show to customers** off = hidden for now. **Archive** = removed (doesn't count toward
  your plan); **Restore** brings it back.
- **Who can see it**: tick privacy groups to show a product only to customers in them
  (e.g. "Hotels only"). No groups = everyone.
- **CSV import / export**: export in the import format, edit in Excel, import back. Preview
  first, then commit; one bad row and nothing is saved, with the row and column named.
  Importing an unchanged description keeps its formatting.

## 4. Prices (Admin → Price lists, Customer groups, Customer prices)

How a customer's price is chosen, first match wins: **their own price** for that size →
their **price list** (with bigger-order breaks, e.g. 10+ for $5.40) → their **group's %
off** → the **base price**.

- **Price lists**: set list prices per size, add quantity breaks, import from CSV, rename,
  archive.
- **Customer groups**: a % off for everyone in the group (e.g. Hotels 8%).
- **Customer prices**: give each customer a list and group right in the table. Open one for
  their own prices and the **price check**, which shows the final price and which rule set it.

## 5. Your website (Admin → Website)

Your site is `http://<slug>.localhost:5174`. Signed-out visitors land on your landing page.

- **Landing page**: cover photo, the small line above the headline, the headline (its last
  word is in your brand colour), intro, **About your business** (formatted text, same editor
  as products), delivery areas and days, phone and email. **View your page** opens it.
- The page also shows "how an order travels" with your real cutoff, and the **Apply for a
  trade account** form: business details, contact, password, and a bot check. The applicant
  confirms their email, then appears under Customers → Waiting for approval.
- **Pages** (About us, Delivery info, FAQs, Terms...): **New page** → title (the address is
  filled in for you) → write it in the editor. The toolbar has text style (normal, heading,
  small heading), bold, italic, underline, lists, quote, divider line, link, **photo** (after
  the page is created), **button** (to Apply, Login, Home or another page), undo and redo.
  **Preview** shows it as visitors will. Choose **Draft** or **Published**, and whether it's in
  the top menu, the footer, or both. More than three pages in the menu fold under **More**.
  Reorder with the arrows on the Pages list; **View** opens a published page.
- Plan limits for pages: Starter 3, Growth 10, Pro unlimited.

## 6. Team and settings (Admin → Settings)

- **Team**: invite staff (owner only), resend or cancel invitations, remove people. Staff can
  do almost everything; only the owner changes the website, branding and team.
- **Ordering & branding**: your default order cutoff (e.g. 1 day before at 2:00 pm, with a
  worked example), brand colour (live preview, warns if text would be hard to read), logo.
- **My account**: change password, new backup codes, signed-in devices (sign out one or all).

## 7. The customer's side

1. Visit `http://<slug>.localhost:5174`: the landing page. **Apply for a trade account**.
2. Copy the "confirm your email" link from Terminal 1 and open it.
3. Until approved they see "Your account is waiting for approval". Approve them in the admin.
4. Signed in, they see the **catalogue**: categories, products, sizes, **their own prices**,
   bigger-order deals, GST-free or + GST, search, photos and **More details**.
   (Placing orders comes next.)

## Security, in one paragraph

Every wholesaler's data is kept apart and tested both ways; owners and staff need two-factor;
passwords are never seen by anyone else; sign-in, applying and uploads are rate-limited;
pictures are re-saved safely; text from the editor is stored as checked data (never HTML) and
links are restricted; CSV files can't plant spreadsheet formulas; important actions go to an
audit log. Details: [security.md](security.md).

## What's next

1. **Orders**: cart, checkout, minimum order, on-account terms, order statuses and emails
   (needs answers to the open questions: delivery days, one order per day or several,
   statuses, order numbers, customers cancelling before cutoff).
2. **Standing orders**: weekly templates, nightly generation, cutoff locks, late removals.
3. **Marketing site**: Vendoloop's own homepage, pricing, sign-up.

Before launch: a permanent home for uploaded pictures (Railway volume or Cloudinary), and the
rest of [security.md](security.md) "Still to do before launch".
