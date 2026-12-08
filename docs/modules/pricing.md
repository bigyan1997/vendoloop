# `pricing`: what each café pays

## What it's for

A wholesaler rarely charges every café the same. This module holds **price lists** (with
cheaper prices for bigger orders), **customer groups** (a % off), and **prices set for one
café**, and works out the one price a café pays with `get_price()`. The catalog holds only
the base price; orders (next) will copy the price from here onto each order line.

All prices are **ex GST**, like `Variant.base_price`. GST is added later, per line, by
`common.money`.

## How a price is worked out

`selectors.get_price(customer, variant, qty)` checks these in order. **First match wins**,
and nothing stacks:

| # | Source | When it applies |
|---|---|---|
| 1 | `CustomerPriceOverride` | The café has its own price for this variant. Flat, at any quantity |
| 2 | `PriceList` item | The café is on a live list that prices this variant, and the order reaches a break (below) |
| 3 | `CustomerGroup` | The café is in a group: base price less the group's %, rounded to the cent (half up) |
| 4 | `Variant.base_price` | Nothing above applies |

**Quantity breaks.** A list can have several rows for one variant: 1+ at $4.50, 10+ at $4.10,
50+ at $3.90. The biggest break the quantity reaches wins, for every unit (an order of 12
pays $4.10 each). If a list only has a 10+ row, an order of 3 doesn't use the list at all:
it falls through to the group, then the base price.

**Archived lists** are ignored: cafés on one get their group discount, then the base price.
They stay linked, so restoring the list puts them back on it.

It returns a `Price`: `unit_price`, `source` (`override` / `price_list` / `group` / `base`),
a `label` for people ("Wholesale A (10+)", "Hotels: 8% off"), the `base_price`, and the
café's list `breaks` for that variant (so the portal can show "10+ for $4.10 each").

`selectors.prices_for(customer, variants, qty)` does the same for many variants in **at most
3 queries**, whatever the number of variants (the café catalogue uses it).

**Caching:** none yet. The project brief asks for a Redis cache per (tenant, customer, variant);
Redis arrives with `standing`, so there's a `TODO(standing)` in `selectors.py`. Without it,
a price is 3 small indexed queries.

## Models

All inherit `TenantModel`.

### `PriceList`
`name` (unique among live lists, ignoring case), `archived_at`. Archived, never deleted. Only
live lists count toward the plan's `price_lists` limit (Growth: 10).

### `PriceListItem`
`price_list`, `variant`, `min_qty` (≥ 1), `price` (≥ 0). One row per break; the database
refuses two rows with the same list, variant and `min_qty`.

### `CustomerGroup`
`name` (unique, ignoring case), `discount_percent` (0–100, two decimals, checked by the
database too). Can be deleted, but only when no café is in it: it's a setting, not history.

### `CustomerPricing`
One row per café: `customer` (one-to-one), `price_list` (optional), `group` (optional).
No row = no list and no group. *Why not columns on `accounts.Customer`:* pricing owns
everything about prices, and other apps never write each other's models.

### `CustomerPriceOverride`
`customer`, `variant`, `price`. One per café and variant.

## Functions to call

**Selectors (reads):** `get_price`, `prices_for`, `group_price(base, percent)`, and for the
admin `price_lists_for_admin`, `any_price_list`, `live_price_list_count`, `price_list_items`,
`groups_for_admin`, `pricing_by_customer`, `override_counts`, `overrides_for`, `any_override`.

**Services (writes):** `create_price_list` (plan limit), `rename_price_list`,
`archive_price_list`, `restore_price_list` (plan limit), `set_breaks(request, list,
[VariantBreaks])` (replaces the breaks of each variant named, all or nothing),
`create_group`, `update_group`, `delete_group`, `set_customer_pricing(request, customer,
price_list=..., group=...)` (leave an argument out to keep it, `None` to remove),
`set_override`, `delete_override`. Each one writes an audit entry; price changes log the old
and new prices for every SKU.

Every service also checks that the objects it joins (a list and a variant, a café and a group)
belong to the same wholesaler, so a bug upstream can't mix two wholesalers' data.

## API endpoints

All under `/api/v1/pricing/`, all **Admin** (wholesaler owner or staff with two-factor on).
Another wholesaler's ids return 404, or "doesn't exist" when sent in a body.

| Method | URL | Notes |
|---|---|---|
| GET, POST | `price-lists` | `?archived=1` for archived. Each has `variant_count`, `customer_count` |
| GET, PATCH | `price-lists/<id>` | Rename |
| POST | `price-lists/<id>/archive`, `/restore` | Restore checks the plan limit |
| GET | `price-lists/<id>/items` | Every break: `[{variant, min_qty, price}]` |
| POST | `price-lists/<id>/items` | Replace breaks for the variants sent (example below) |
| POST | `price-lists/<id>/import/preview`, `/commit` | Excel or CSV import (below) |
| GET | `import/template` | Excel template (`?type=csv` for CSV) |
| GET, POST | `groups` | |
| GET, PATCH, DELETE | `groups/<id>` | Delete refused while cafés are in it (`group_in_use`) |
| GET | `customers` | Every café with its list, group and number of own prices |
| GET, PATCH | `customers/<id>` | `{"price_list": 3, "group": null}`; leave a key out to keep it |
| GET, POST | `customers/<id>/overrides` | POST `{variant, price}` sets or changes one |
| PATCH, DELETE | `overrides/<id>` | |
| GET | `customers/<id>/quote?variant=<id>&qty=<n>` | Price check: the price, `source` and `label` |

Set breaks:

```json
{ "variants": [
  { "variant": 12, "breaks": [{ "min_qty": 1, "price": "4.50" }, { "min_qty": 10, "price": "4.10" }] },
  { "variant": 15, "breaks": [] }
] }
```

An empty `breaks` takes the variant off the list. Returns `{"variants_changed": n}`; saving the
same prices again changes nothing and logs nothing.

**Cafés** see their prices through `GET /api/v1/catalog/browse`: each variant has `price`
(theirs, for one) and `breaks` (only cheaper bigger-order prices). They never see the base
price, their group or how the price was worked out.

## Import (Excel or CSV)

| Column | Required | Example | Notes |
|---|---|---|---|
| `sku` | yes | BRD-SD-800 | Case doesn't matter |
| `price_ex_gst` | yes | 4.50 | `$` and `,` are fine. **Blank = take the SKU off the list** |
| `min_qty` | no | 10 | Blank = 1 |

- Each SKU in the file ends up with exactly the breaks in the file; SKUs not in the file keep
  their prices.
- Unknown or archived SKUs, a repeated SKU + `min_qty`, or a blank price next to other rows for
  that SKU are errors. **Any error means nothing is saved.**
- Same file safety as the product import (shared `common/csv_files.py`): .xlsx or .csv, 2 MB,
  5,000 rows, formula cells refused.

## Tests

`pricing/tests/`: the four sources in order, no stacking, quantity breaks at every edge,
archived lists, rounding, bulk = single, query count, every endpoint, plan limits, audit
entries, CSV import, and **tenant isolation** (another wholesaler's lists, groups, cafés,
variants and overrides can't be seen, changed or used). `catalog/tests/test_browse.py` checks
each café sees only its own price.

```bash
cd backend && source .venv/bin/activate && pytest pricing catalog
```
