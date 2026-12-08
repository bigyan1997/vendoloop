# `orders`: carts, checkout and orders

## What it's for

A customer (café) picks products, chooses a delivery day and places an order. The wholesaler
sees every order by delivery day, can change it, cancel it and mark it delivered. This module
holds the orders and every rule about them: delivery days, cutoffs, the minimum order,
prices copied at the time of ordering, GST and order numbers.

The cart itself lives in the browser until the order is placed (see "The cart" below).

## Models

### `Order`

| Field | Meaning |
|---|---|
| `number` | 1001, 1002, ... **per wholesaler** (unique per tenant). Taken from `Tenant.next_order_number` inside the same transaction, so two orders at once never share a number and a refused order doesn't use one up |
| `customer` | The café. `PROTECT`: a customer with orders can't be deleted (nothing is ever deleted anyway) |
| `delivery_date` | A calendar day (Sydney). Several orders for one customer and day are allowed: they go out as **one delivery** and count together for the minimum |
| `status` | `submitted` → `locked` → `delivered`, or `cancelled`. See "Statuses" |
| `reference`, `note` | The customer's own reference (e.g. a PO number, 50 characters) and a note (500) |
| `placed_by`, `placed_by_name`, `placed_by_staff` | Who placed it. `placed_by_staff` = the wholesaler's team, using View as customer. The name is copied so it survives the person leaving |
| `subtotal`, `gst`, `total` | Ex GST, GST, inc GST. Recalculated from the lines after every change |
| `payment_terms_days` | Copied when placed (the customer's own terms, else the wholesaler's) |
| `locks_at` | The earliest cutoff among its lines: when the order starts showing as Locked |
| `cancelled_at/by`, `cancel_reason` | Set by the office. The reason is emailed to the customer |
| `delivered_at/by` | Set by the office from the delivery day onwards |
| `standing_order`, `scheduled_for`, `below_minimum` | Set on orders made from a regular order (see [standing.md](standing.md)). `below_minimum`: made under the minimum and flagged to the office |

### `OrderLine`

| Field | Meaning |
|---|---|
| `variant` | The product size. `PROTECT` |
| `options` | The customer's choices for a product with options, e.g. `{"Cut": "Thin 14mm"}`: checked against the product and copied in its spelling. `{}` for products without options |
| `sku`, `product_name`, `variant_name`, `unit`, `pack_size` | **Copies**, so the order reads the same even if the product is renamed or archived later |
| `quantity` | 1 to 9,999 |
| `unit_price`, `gst_applicable`, `line_total`, `line_gst` | **Copied when placed**: later price changes don't touch existing orders. GST is rounded per line (`common.money`) |
| `lock_at` | This product's cutoff for this delivery day (variant → category → wholesaler default) |
| `changed_after_cutoff` | The office changed the quantity, or added it, after the cutoff (for the production list) |
| `removed_at`, `removed_by`, `late_removal` | Lines are never deleted: removing sets `removed_at`. `late_removal` = removed by the office after the cutoff |

One live line per product size **and choice** per order (constraint
`order_line_one_per_variant_options`, ignoring removed lines). Adding the same product with the
same choice adds to the quantity; a different choice is another line, priced at its own quantity.

## Statuses

| Status | Meaning | Customer can change? | Office can change? |
|---|---|---|---|
| Submitted | Placed, before the first cutoff | Yes, each product until its own cutoff | Yes |
| Locked | Past the cutoff (`locks_at`) | No | Yes, flagged |
| Delivered | Marked delivered by the office | No | No |
| Cancelled | Cancelled by the office, with a reason | No | No |

**Locked is shown on the fly** (`Order.shown_status`: submitted and `locks_at` has passed),
and the job `orders.tasks.lock_due_orders` (every 5 minutes) saves it. Filters and the API
treat both the same way.

## Functions to call

**Selectors** (reads): `minimum_order(customer)`, `payment_terms_days(customer)`,
`delivery_dates(tenant, count=12)`, `is_delivery_date(tenant, day)`,
`date_total(customer, day)`, `orders_for_customer`, `order_for_customer`,
`orders_for_admin(tenant, date_from, date_to, status, customer_id, search)`,
`order_for_admin`, `same_delivery(order)`, `order_summary(tenant)` (dashboard),
`customer_order_stats(customer)`, `usuals(customer)`, `generated_orders(standing_order)`.
Holiday dates (`tenants.TenantHoliday`) are never delivery dates.

**Services** (writes, all in a transaction, all audit-logged):

| Function | Does |
|---|---|
| `quote(customer, day, lines)` | Prices a cart for a day **without saving**: each line's price (with quantity breaks), GST, cutoff and any problem (`unavailable`, `cutoff`), the totals, and how much is missing for the minimum |
| `place_order(request, customer, delivery_date, lines, reference, note)` | Checks everything again, takes the next number, saves, emails |
| `change_quantity(request, order, line, qty, as_office)` | New quantity, **priced again at today's price for the new quantity** (so quantity breaks apply) |
| `remove_line(...)` / `add_line(...)` | Remove one product / add one (or more of one already there) |
| `cancel_order(request, order, reason, source, notify)` | Office only (or a regular order's skip/pause). Emails the customer unless `notify=False`. Sends the `order_cancelled` signal |
| `create_generated_order`, `sync_generated_order` | Used by `standing` to make and update orders from a regular order |
| `lock_due_orders(tenant)` | Saves `locked` once the first cutoff has passed (the 5-minute job) |
| `mark_delivered(request, order)` | Office only, from the delivery day |

`as_office=True` is the wholesaler's team in the admin; `False` is the customer (or staff
viewing as the customer, who follow the customer's rules).

## API endpoints

All under `/api/v1/orders/`. Money is always a string like `"12.50"`.

**Customers** (approved customers, or staff viewing as one; the customer is never taken from
the request body):

| Method | URL | Does |
|---|---|---|
| GET | `checkout` | `delivery_dates` (next 12, each with `ordered_total` already ordered that day and `order_by`: when most products close for it, from the wholesaler's default cutoff), `minimum_order`, `payment_terms_days`, `ordering_paused`, `contact {name, phone, email}` (who to call to cancel) |
| GET | `usuals` | "Order again": up to 12 products this customer ordered most in the last 12 weeks, most often first, with the quantity they ordered last time: `[{variant, quantity, times}]`. Only their own orders; cancelled orders and removed lines don't count. The page shows only the ones they can still order |
| POST | `quote` | `{delivery_date, lines: [{variant, quantity, options}]}` (`options` only for products that have them, e.g. `{"Cut": "Thin 14mm"}`); a line's `problem` can be `options` (missing or unknown choice) → prices, problems, totals, `minimum`, `other_orders_total`, `shortfall`, `ok`. Nothing is saved. 600 an hour |
| GET | `?show=upcoming` (default) or `?show=past` | Their orders (upcoming = from today, not delivered) |
| POST | (the list) | Place an order: `{delivery_date, lines, reference, note}` → 201 with the order. 60 an hour per person |
| GET | `{number}` | One order with `lines` (each with `can_change`), `removed_lines`, `same_delivery` |
| PATCH, DELETE | `{number}/lines/{id}` | `{quantity}` / remove one product. Before its cutoff only |

**Wholesaler admin** (owners and staff, two-factor on):

| Method | URL | Does |
|---|---|---|
| GET | `admin` | `?from=&to=` (delivery dates), `status` (`submitted`, `locked`, `delivered`, `cancelled`, `open`), `customer`, `search` (order number, customer name or reference), `sort=upcoming`. Returns `{results, truncated}` (500 at most) |
| GET | `admin/summary` | Dashboard: open orders for today and tomorrow (`orders`, `customers`, `total` ex GST) and the number upcoming |
| GET | `admin/{number}` | One order |
| POST | `admin/{number}/lines` | Add a product `{variant, quantity}` at the customer's price |
| PATCH, DELETE | `admin/{number}/lines/{id}` | Change / remove, even after the cutoff (flagged) |
| POST | `admin/{number}/cancel` | `{reason}` (required, 300 characters) |
| POST | `admin/{number}/delivered` | From the delivery day onwards |

Errors come back as `{detail, code}`: `not_a_delivery_day`, `cutoff_passed`,
`product_unavailable`, `below_minimum`, `bad_lines`, `ordering_paused` / `not_approved` (403),
`cannot_cancel` (403), `order_closed`, `not_delivery_day_yet`, `bad_options` (a product's
options not chosen, or a choice it doesn't offer).

## Business rules (all in `services.py`, never only in the screens)

1. **Delivery days** are the wholesaler's weekdays (`Tenant.delivery_weekdays`, Monday to
   Friday by default), from today up to 90 days ahead.
2. **Cutoff per product**: a product can't be ordered, increased or removed by the customer
   once its cutoff for that day has passed. One product too late = nothing is saved, and the
   message names the product.
3. **Only products this customer can see** (shown, not archived, in their privacy groups, this
   wholesaler's). Checked with `catalog.selectors.orderable_variants`.
4. **Prices** come from `pricing` at the line's own quantity and are copied onto the line.
5. **Minimum order** (ex GST) is per customer **per delivery day**: all their open orders for
   that day count together, so a small top-up order is fine once the day's total is over it.
   The wholesaler sets it (0 = none); a customer can have their own (`Customer.minimum_order_override`, 0 = none for them).
   A customer's change that would drop the day below the minimum is refused.
6. **Customers can't cancel.** They can remove products before the cutoff, but not the last
   one; to cancel they contact the wholesaler (the message gives the phone and email). Only
   the office cancels, with a reason that is emailed to the customer.
7. **The office can change an open order at any time.** After a product's cutoff the change
   is flagged (`changed_after_cutoff`, `late_removal`) for the production list.
8. **Paused or unapproved customers** can't place or change orders
   (`accounts.services.ensure_can_place_orders`).
9. **Options:** every option of the product must be chosen, from its own choices (case doesn't
   matter); nothing else is accepted. Lines with different choices stay apart.
10. **Payment is on account**: the terms in days (wholesaler default 14, or the customer's own)
   are copied onto the order. Card payments come later.

## Emails

Plain text, sent after the transaction commits (`orders/emails.py`, templates in
`orders/templates/orders/email/`):

- **Order placed:** a copy to the customer's people, and "New order" to the wholesaler's
  `orders_email` (Settings), or to the owner and staff when that's empty.
- **Order cancelled:** to the customer's people, with the reason.

## The cart (frontend)

The cart is kept in the browser (`portal/cart.jsx`) until the order is placed: only product IDs
(with the choices, for products with options: `portal/ordering.js` `lineKey`), quantities and
the chosen day, never prices. Prices, cutoffs and the minimum always come from
`quote`, and everything is checked again when the order is placed. One cart per person and
customer; staff viewing as a customer get a separate cart in that browser tab only.

## Tests

`orders/tests/test_orders.py` (39 tests): numbering per wholesaler, prices and quantity
breaks, GST per line for mixed GST/GST-free, merging repeats, date rules, cutoffs (nothing
saved, no number used), hidden/restricted/other wholesaler's products, the minimum per day and
per customer, quote saves nothing, paused/pending/signed-out, view as customer, isolation
between customers and between wholesalers, customer changes (repricing, cutoff, last product,
minimum), office changes (flags, merging, cancel with email, delivered), dashboard summary.
Settings and customer overrides are tested in `tenants/tests/test_ordering_settings.py` and
`accounts/tests/test_customer_admin.py`.

```
cd backend && source .venv/bin/activate && pytest orders
```
