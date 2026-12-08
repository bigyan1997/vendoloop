# `standing`: regular orders (standing orders)

## What it's for

Most customers order the same things for the same day every week. A **regular order** (called
a standing order in the code) is set up once: a weekday and a list of products. Every night a
job turns it into real orders for the next 14 days. Those are ordinary orders (`orders.Order`),
so prices, GST, cutoffs, the minimum and office changes all work exactly as for any order.

On screen it's always called **"Regular order"**.

## Models

### `StandingOrder` (the template)

| Field | Meaning |
|---|---|
| `customer` | The customer. `PROTECT` |
| `weekday` | 0 = Monday ... 6 = Sunday. Must be one of the wholesaler's delivery days. **One per customer per weekday** (constraint) |
| `reference`, `note` | Copied onto every order made from it |
| `paused_at`, `paused_by` | Set while paused. `is_active` = not paused |
| `created_by` | Who set it up |

### `StandingOrderLine`

`variant` + `options` (the choices, for products with options) + `quantity` (1 to 9,999), one
line per product size and choice. Up to 100 lines. "Every week"
edits replace the lines; orders already made keep their own copies.

### `StandingOrderSkip`

`(standing_order, scheduled_for)`, unique. A week the customer skipped (or the office
cancelled), so the nightly job never makes it again.

### On `orders.Order`

| Field | Meaning |
|---|---|
| `standing_order` | The regular order it was made from (empty for ordinary orders) |
| `scheduled_for` | The weekday it belongs to. Usually the delivery date; differs when a holiday moved it |
| `below_minimum` | Made below the minimum order: flagged to the office, not refused |

Constraint `order_one_per_standing_day`: one live (not cancelled) order per regular order per
day, so the job can't make doubles even if two runs overlap.

## Functions to call

**Selectors:** `for_customer(customer)`, `one_for_customer(customer, pk)`, `WEEKDAYS`.
From `orders.selectors`: `generated_orders(standing_order, upcoming=False, include_cancelled=True)`.

**Services** (`standing/services.py`, all audit-logged):

| Function | Does |
|---|---|
| `create_standing_order(request, customer, weekday, lines, reference, note)` | Checks the day and the products, saves, makes the next 14 days of orders straight away |
| `update_standing_order(request, so, lines, reference, note)` | "Every week": new lines; upcoming orders follow for every line that hasn't reached its cutoff |
| `pause(request, so)` / `resume(request, so)` | Pause cancels upcoming orders no cutoff has reached (no email). Resume makes them again |
| `skip_week(request, order, as_office)` | Skip one delivery. Customers until the order's earliest cutoff; the office any open one |
| `generate_for(so, today=None)` / `generate_for_tenant(tenant)` | The nightly job. Safe to run any number of times |

From `orders.services`: `create_generated_order`, `sync_generated_order`, `lock_due_orders(tenant)`.

**How the modules talk:** `orders` doesn't import `standing`. When the office cancels a
generated order, `orders` sends the signal `orders.signals.order_cancelled(order, source)`;
`standing/receivers.py` listens and records a skip.

## Background jobs (Celery)

| Job | When (Sydney time) | Does |
|---|---|---|
| `standing.tasks.generate_standing_orders` | 1:00 am | Makes missing orders for the next 14 days, wholesaler by wholesaler |
| `orders.tasks.lock_due_orders` | Every 5 minutes | Saves `locked` on orders whose first cutoff has passed |

Run them by hand: `python manage.py generate_standing_orders`.

## API endpoints

All under `/api/v1/standing/`.

**Customers** (approved customers, their own only):

| Method | URL | Does |
|---|---|---|
| GET, POST | `` | Their regular orders / set one up: `{weekday, lines: [{variant, quantity}], reference, note}` |
| GET, PUT | `{id}` | One / change it "every week" (`{lines, reference, note}`; the day can't change) |
| POST | `{id}/pause`, `{id}/resume` | Pause or resume |
| POST | `orders/{number}/skip` | Skip that week's delivery, before its first cutoff |

Each regular order comes back with `weekday_name`, `active`, `lines` (each with `available`:
whether they can still order it) and `upcoming` (orders already made: number, date, status,
total).

**Wholesaler admin** (owners and staff): the same under `admin/customers/{customer_id}/...`,
plus `admin/orders/{number}/skip`.

Errors: `not_a_delivery_weekday`, `standing_day_taken`, `bad_lines`, `product_unavailable`,
`not_a_regular_order`, `cutoff_passed`, `ordering_paused` / `not_approved` (403).

## Business rules (agreed 08/12/2026)

1. One regular order per customer per weekday, on one of the wholesaler's delivery days.
2. The job makes orders from tomorrow to 14 days ahead. Products the customer can't order any
   more, or that are already past their cutoff, are **left out** and the customer gets one
   email naming them. If nothing is left, no order is made that day.
3. **Below the minimum:** the order is made anyway and flagged (`below_minimum`), so a
   regular customer never silently misses a delivery.
4. **Holidays** (`tenants.TenantHoliday`): the wholesaler chooses to skip that delivery or
   move it to the next delivery day (`Tenant.holiday_rule`).
5. **"This week only"** = change the order itself, as usual. **"Every week"** = change the
   regular order; upcoming orders follow, but a line past its cutoff never changes.
6. **Pause** makes no new orders and cancels upcoming ones that haven't reached any cutoff.
   Nothing is deleted. **Resume** makes them again.
7. **Skip** one week until that order's earliest cutoff. Skipped weeks aren't made again.
8. **No email for each generated order** (too noisy). They show in My orders with a "Regular
   order" tag.
9. Paused or unapproved customers get no orders.

## Tests

`standing/tests/test_standing.py` (generation, no doubles, delivery days, products left out,
cutoffs, minimum flag, holidays both ways, every-week edits and locked lines, this-week-only,
pause/resume, skip, office cancel as skip, the lock job, isolation between wholesalers) and
`standing/tests/test_api.py` (permissions, one customer can't see another's, admin access).

```
cd backend && source .venv/bin/activate && pytest standing
```
