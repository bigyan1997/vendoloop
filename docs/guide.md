# Vendoloop: what's built and how to use it

A walkthrough of every feature that works today, in the order you'd show it. Addresses are
for local development (`<slug>` is a wholesaler's subdomain, e.g. `northside`).

**Built:** the wholesaler's admin (orders, customers, products, prices, website, team,
settings) and the customer side (landing page, applying, signing in, catalogue with their own
prices, cart, placing and changing orders, order emails).
Vendoloop's own website (homepage, pricing, "Start free trial" waitlist, log in) is section 10.
**Not built yet:** standing orders (and the job that locks orders at cutoff), billing. See "What's next" at the end.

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
3. You land on the **Dashboard**: orders for today and tomorrow, customers waiting for
   approval, open invitations, and plan usage (customers, products, price lists, admin users,
   pages) against your plan's limits.
4. **Visit site** at the top of the sidebar opens your product catalogue in a new tab, the
   way customers see it: read-only, at base prices, with products for some customers only
   tagged. **Homepage** in its top menu opens your public home page; **Back to admin** returns.
   Customers' top menu has a **Homepage** link too.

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
- **Minimum order and payment terms** (on the customer's page): give one customer their own
  minimum (0 = none for them) or terms. Empty = your defaults from Settings.
- **Orders** (on the customer's page): their latest orders, and **All their orders**.
- **Customer types** (Admin → Customer types): your own list, e.g. Café, Hotel, Coffee cart.

## 3. Products (Admin → Products, Categories, Suppliers, Privacy groups)

- **Categories**: up to three levels (choose **Inside** to put Loaves inside Breads), order,
  show/hide (hiding one hides everything inside it), and an optional own order cutoff, which
  its subcategories use too. **Delete** works on empty categories only; **Delete empty
  categories** clears out every unused one at once, e.g. after re-importing.
- **Also show in** (on a product): other categories customers can find it in, e.g. Best
  sellers or Gluten free.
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
- **Each row** has **View** (the product as customers see its card, at base prices), **Edit**
  and **Archive** (Restore in the Archived tab). Products are archived, never deleted, so
  past orders and invoices keep them.
- **Who can see it**: tick privacy groups to show a product only to customers in them
  (e.g. "Hotels only"). No groups = everyone.
- **Import / export**: import from an **Excel (.xlsx) or CSV** file (templates for both);
  export in the import format, edit in Excel, import back. Preview
  first, then commit; one bad row and nothing is saved, with the row and column named.
  Importing an unchanged description keeps its formatting.
- **Moving from B2B Wave**: in B2B Wave, Products → Export. Here, Products → Import, choose
  **"B2B Wave export"**, pick the file, **Check file**, then **Import**. The preview lists
  anything left out or changed (switched-off products, private ones brought in hidden,
  repeated SKUs, options to add by hand).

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
  worked example); **delivery days** (Monday to Friday to start), **minimum order** per
  delivery day (ex GST, empty = none), **payment terms** in days (14 to start), and an email
  for new orders (empty = owner and staff); what happens to a **regular order on a holiday**
  (skip it, or move it to the next delivery day); **holidays** (dates you don't deliver:
  customers can't choose them); brand colour (live preview, warns if text would be
  hard to read), logo.
- **My account**: change password, new backup codes, signed-in devices (sign out one or all).

## 7. The customer's side

1. Visit `http://<slug>.localhost:5174`: the landing page. **Apply for a trade account**.
2. Copy the "confirm your email" link from Terminal 1 and open it.
3. Until approved they see "Your account is waiting for approval". Approve them in the admin.
4. Signed in, they see the **catalogue**: categories, products, sizes, **their own prices**,
   bigger-order deals, GST-free or + GST, search, photos and **More details**.

## 8. Ordering (the customer)

1. In the catalogue, press **Add** on a size; it becomes − / + (or type a number).
   The bar at the bottom and **Cart** in the menu show how many products are in the cart.
   A product with **options** (e.g. Cut: Uncut / Thin 14mm) shows a drop-down first: Add stays
   greyed out ("Choose cut") until they pick. Each choice is its own line in the cart and on
   the order. You set options on the product's page in the admin (**Options** section).
2. **Cart**: pick a **delivery day** (your delivery days, next 12). Each product shows its price
   for that quantity (10+ deals kick in by themselves) and when it must be ordered by. Products
   past their cutoff for that day say **"Too late for Tue 08/12"** and don't count: choose a
   later day or remove them.
3. The summary shows subtotal (ex GST), GST, total, and the **minimum** for the day: "Add
   $17.50 more" until it's reached. If they already ordered for that day, it counts.
4. Optional reference (PO number) and note, then **Place order**. They get order #1001 on
   screen and by email; you get a "New order" email.
5. **My orders**: upcoming and past, grouped by day ("2 orders, one delivery").
6. **An order**: change a quantity (**Save quantity**) or **Remove** a product until **that
   product's** cutoff; after it, it says Locked. The last product can't be removed: to cancel,
   they contact you (your phone and email are shown). **Order more for this day** starts a
   top-up order for the same day.

7. **Regular orders** (menu): set up the same order for the same day every week. Choose the
   day, add products (or **Start with what's in my cart**), save. Orders for the next two
   weeks appear straight away in My orders, tagged **Regular order**, and a new one is made
   every night. Change one week by editing that order as usual; change **every week** on the
   Regular orders page. **Skip this delivery** on an order (until its cutoff), or **Pause**
   the whole regular order (upcoming orders are cancelled; **Resume** brings them back).

Demo tip: it's easiest to show at a moment when tomorrow's cutoff hasn't passed (before
2:00 pm with the default cutoff), or pick a day further out.

## 9. Orders (the office: Admin → Orders)

- **Orders** lists every order by delivery day with the day's count, customers and total ex
  GST. Switch **Upcoming / Today / Tomorrow / Past / All**, filter by status, search by order
  number, customer or reference, **Export CSV**.
- **Statuses:** Submitted (customer can still change) → Locked (past the cutoff) → Delivered;
  or Cancelled.
- **An order**: **Change** a quantity, **Remove** or **Add product** (at the customer's own
  price) any time while it's open; after a product's cutoff the change is flagged ("Changed
  after cutoff", "Late removal") for the production list later.
- **Cancel order** needs a reason; the customer is emailed with it.
- **Mark delivered** from the delivery day.
- **Ordering for a customer** (e.g. they phone in): **View as customer** from their page,
  add products, cart, **Place order for …**. The order shows "Your team".
- **Regular order** tags orders made from a customer's regular order; **Under minimum**
  means it was made below the minimum (never refused, so a regular delivery isn't missed).
  A customer's page shows their regular orders, with **Pause** / **Resume**. Cancelling one
  week's order counts as skipping that week.
- New regular orders appear every night at 1:00 am, and orders show **Locked** once their
  cutoff passes. Both need the background jobs running (see the README).
- In development, the order emails are printed in Terminal 1.

## 10. Vendoloop's own website (http://localhost:5174)

The main address, with no wholesaler in front, is Vendoloop's own website.

- **Homepage:** "Still taking orders by text at 10 pm?" compares life without and with
  Vendoloop; **See it working** has tabs with real screenshots (click them, or use the arrow
  keys). The menu links scroll to Features, How it works and Integrations. Things not
  built yet say "On the way". On a phone, the menu is behind the **Menu** button.
- **Pricing** (`/pricing`): the three plans, add-ons, the full comparison and questions.
  **Start free trial** on a plan opens the form with that plan chosen; **Talk to us** on Pro
  also ticks "I'd like a walkthrough".
- **Start free trial** (`/start`) and **Book a demo** (`/start?demo=1`): a wholesaler fills
  in their business details. They get a thank-you email and you get "New waitlist entry"
  (both printed in Terminal 1 in development). See every entry in the Django admin
  (http://localhost:8001/django-admin/ → **Waitlist**), where you can set its status and add
  notes. To give them an account, open the entry and click **Set up account** (top right):
  check the business name and web address it suggests, then **Create account and send
  invitation**. They get an email to choose their password, and the entry is marked
  "Account set up".
- **Log in** (`/login`): type `northside` and it takes you to Northside's own sign-in page.
- A wrong wholesaler address (e.g. http://nosuch.localhost:5174) says "No wholesaler at this
  address".
- To change any words or prices on the website: `frontend/src/marketing/content.js`.

## Security, in one paragraph

Every wholesaler's data is kept apart and tested both ways; owners and staff need two-factor;
passwords are never seen by anyone else; sign-in, applying and uploads are rate-limited;
pictures are re-saved safely; text from the editor is stored as checked data (never HTML) and
links are restricted; CSV files can't plant spreadsheet formulas; important actions go to an
audit log. Details: [security.md](security.md).

## What's next

1. The rest of phase 1: late-removal fees, and polishing the customer and admin screens.
2. Then phase 2: production lists for suppliers, Excel/CSV/email to cart, delivery zones.

Before launch: a permanent home for uploaded pictures (Railway volume or Cloudinary), and the
rest of [security.md](security.md) "Still to do before launch".
