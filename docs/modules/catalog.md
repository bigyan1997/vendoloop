# `catalog`: what a wholesaler sells

## What it's for

Each wholesaler's products: suppliers, categories, products and the **variants** cafés actually
order (sizes and packs, each with its own SKU, price and GST flag). It also decides **which
cutoff applies** to a variant, and imports products from a CSV file. Prices shown to cafés
come from the `pricing` module; the catalog holds only the base price.

## Models

All inherit `TenantModel`, so every row belongs to one wholesaler.

### `Supplier`
`name` (unique per wholesaler, ignoring case), `email`, `phone` (Australian format), `is_active`.
Production lists (phase 2) are sent to suppliers. Never shown to cafés.

### `Category`
`name` (unique among its siblings, so "Quiches" can sit under two parents; no `/` or `;`,
which separate categories in imports), `parent` (empty = top level), `sort_order`,
`is_active`, and an optional cutoff (`cutoff_days_before` + `cutoff_time`, both or neither).
**Up to 3 levels**, e.g. Breads > Loaves > Sourdough (`MAX_CATEGORY_DEPTH`); no loops.
`path` = "Breads / Loaves / Sourdough". Switching a category off hides its products and
everything under it. Only an **empty** category (no products, archived included, and no
subcategories) can be deleted.

### `Product`
`name`, `description_rich` + `description` (below), `category` (required, the main one: cutoffs
and the admin list use it), `extra_categories` (optional, where else it shows, e.g. Dietary >
Vegan), `supplier` (optional), `image_url` (Cloudinary
only), `is_active` (off = hidden from cafés for now), `archived_at` (archived = removed; doesn't
count toward the plan). Two live products can't share a name (ignoring case), because names
link CSV rows to products. `privacy_groups`: empty = every customer sees it (see below).
`image`: an uploaded photo (saved through `set_product_image` only, so always a clean WebP at
most 1200 px; see `common/images.py`). The API's `photo_url` is the uploaded photo, else
`image_url`, else `null`; the customer catalogue gets the same value as `image_url`.

**Options** (`options`, `catalog/options.py`, agreed 08/12/2026). Choices the customer makes
when ordering, like B2B Wave: one product, pick an option before adding it. Stored as
`[{"name": "Cut", "choices": ["Uncut", "Thin 14mm"]}]`: up to 3 options, 2 to 30 choices each
(names 40 characters, choices 60), no repeats (ignoring case); spaces are tidied. **Every
option must be chosen, and the price is the same whatever is chosen**: a size with its own
price is a variant. The choice is checked and copied onto the order line (see
[orders.md](orders.md)). Changing options never touches placed orders; a regular order using
a removed choice leaves that product out (the customer is emailed). The admin product page
has an Options section; the customer catalogue gets `options` on each product.

**Descriptions.** `description_rich` is the formatted description (rich-text JSON with the
`simple` profile: paragraphs, lists, bold, italic, underline, links; 2,000 characters; see
[common.md](common.md)). `description` is its **plain-text copy**, used for search, the
two-line preview on catalogue cards and CSV export/import. Always change them together with
`services.description_fields(rich=...)` or `(text=...)`. The API accepts either: a formatted
description wins; plain text (older clients) becomes one paragraph per line.

### `PrivacyGroup` (who can see restricted products)
`name` (unique per wholesaler, ignoring case) and `customers` (many-to-many to
`accounts.Customer`). Agreed rules (07/12/2026):
- A product with **no** privacy groups is shown to every approved customer.
- A product with one or more groups is shown **only** to customers in at least one of them.
- A customer can be in several groups.
- A group can't be deleted while any product (archived ones too) is restricted to it:
  `privacy_group_in_use`. Otherwise deleting it would suddenly show those products to everyone.
- The admin's own screens (price lists, own prices) still list every product.

### `Variant`
What a café orders.

| Field | Meaning |
|---|---|
| `sku` | Product code, unique per wholesaler ignoring case, **even when archived**. Letters, numbers, `. _ / -`, no spaces |
| `name` | e.g. "800g single", "Case of 6" |
| `unit` | each, kg, g, l, ml, pack, case, box, tray, bag, dozen |
| `pack_size` | How many units in one (6 for a case of 6, 2.5 for a 2.5 kg bag). Above 0 |
| `base_price` | AUD **ex GST**, 2 decimals, not negative |
| `gst_applicable` | Yes/no, **no default**: must be chosen. Lots of food is GST-free |
| `cutoff_days_before` / `cutoff_time` | Optional own cutoff (both or neither) |
| `sort_order`, `is_active`, `archived_at` | As for products |

The database itself enforces: unique SKUs and names, price ≥ 0, pack size > 0, cutoff pairs,
GST flag present. So the rules hold even if a bug skips the service layer.

## Cutoffs

`selectors.cutoff_rule(variant)` returns the first that is set:

1. the variant's own cutoff
2. its category's cutoff, else the nearest parent category's
3. the wholesaler's default (`Tenant.default_cutoff_*`, 1 day before at 14:00 unless changed)

`selectors.lock_at(variant, delivery_date)` = (delivery date − days before) at the cutoff time,
**Sydney time** (daylight saving handled). Orders and standing orders will use it to lock
quantities. The admin API shows each variant's effective cutoff and where it comes from:
`"cutoff": {"days_before": 1, "time": "14:00", "source": "tenant"}`.

## Functions to call

**Selectors (reads):** `cutoff_rule`, `lock_at`, `orderable_variants(tenant, customer)` (what
this customer may order right now: variant, product and category all on, nothing archived, and
not restricted to privacy groups they're not in; orders must check against this),
`browse(tenant, customer)`, `live_product_count(tenant)`, `product_counts(tenant)` (shown /
hidden / archived, for the dashboard), `privacy_groups_for_admin`, `privacy_group_ids_for(customer)`,
and the `*_for_admin` lists.

**Services (writes):** `create_supplier`, `update_supplier`, `create_category`,
`update_category`, `create_product(request, tenant, data, variants)`, `update_product`,
`archive_product`, `restore_product`, `add_variant`, `update_variant`, `archive_variant`,
`restore_variant`, `create_privacy_group`, `rename_privacy_group`, `delete_privacy_group`,
`set_product_privacy_groups`, `set_customer_privacy_groups`. Each one checks duplicates and the plan limit (when adding or restoring a
product, with the wholesaler row locked so two requests can't both slip under it), and writes an
audit entry. Updates log `{"field": [old, new]}`, so **every price change is on record**.

## API endpoints

All under `/api/v1/catalog/`. Admin = wholesaler owner or staff **with two-factor on**.
Another wholesaler's ids always return 404, and a category or supplier id from another
wholesaler is refused as "doesn't exist".

| Method | URL | Who | Notes |
|---|---|---|---|
| GET, POST | `suppliers` | Admin | |
| GET, PATCH | `suppliers/<id>` | Admin | |
| GET, POST | `categories` | Admin | Each with `parent` and `path`. Errors: `duplicate_name`, `bad_category_parent` (4 levels, or inside itself) |
| GET, PATCH, DELETE | `categories/<id>` | Admin | DELETE only an empty one (`category_in_use` otherwise) |
| POST | `categories/delete-empty` | Admin | Deletes every empty category, e.g. after re-importing: `{deleted: n}` |
| GET | `products` | Admin | `?archived=1`, `?category=<id>`, `?q=<name or SKU>` |
| POST | `products` | Admin | Product plus at least one variant (example below) |
| GET, PATCH | `products/<id>` | Admin | |
| POST, DELETE | `products/<id>/image` | Admin (30 an hour each) | POST a file in form field `file` (JPG, PNG or WebP, up to 5 MB) to replace the photo; DELETE removes it. Returns the product. Not an image → 400 `{"file": [...]}`. Audit-logged (`catalog.product.image_updated` / `image_removed`) |
| POST | `products/<id>/archive`, `/restore` | Admin | Restore checks the plan limit |
| POST | `products/<id>/variants` | Admin | Add a variant |
| GET, PATCH | `variants/<id>` | Admin | |
| POST | `variants/<id>/archive`, `/restore` | Admin | |
| GET | `import/template` | Admin | Excel template with an example row (`?type=csv` for CSV) |
| POST | `import/preview` | Admin | Multipart `file`. What would change; saves nothing |
| POST | `import/commit` | Admin | Same file again. Saves all rows, or none (400 with errors) |
| GET, POST | `privacy-groups` | Admin | `{name}`. Each comes back with `product_count` and `customer_ids` |
| PATCH, DELETE | `privacy-groups/<id>` | Admin | Rename; delete only when no product uses it |
| GET, PUT | `customers/<id>/privacy-groups` | Admin | `{"privacy_groups": [1, 4]}`: which groups one customer is in |
| GET | `browse/preview` | Owner, staff | The same, for the team's "Visit site" preview: every product any customer could see (`only_some_customers` flags privacy-group products), at **base** prices |
| GET | `browse` | Approved café | Categories in tree order (each with `parent`; parents without products of their own included when something under them has some) → products (a product appears under its main and extra categories) → variants, each variant with the customer's `price`, `breaks`, and `notice_days` / `closes_at` (how many days before delivery it closes, and at what time). Pending/rejected: 403 |

Create a product:

```json
{
  "name": "Sourdough loaf",
  "category": 3,
  "supplier": 1,
  "variants": [
    { "sku": "BRD-SD-800", "name": "800g single", "unit": "each", "base_price": "6.50", "gst_applicable": false },
    { "sku": "BRD-SD-C6", "name": "Case of 6", "unit": "case", "pack_size": "6", "base_price": "36.00", "gst_applicable": false }
  ]
}
```

`browse` shows cafés only what they need: no supplier, no archived or switched-off items, and
only **their own** price: each variant has `price` (from `pricing.prices_for`, at quantity 1)
and `breaks` (cheaper bigger-order prices from their list). Never the base price.

## Import (Excel or CSV)

One row per variant. Rows with the same product name become one product.

| Column | Required | Example | Notes |
|---|---|---|---|
| `sku` | yes | BRD-SD-800 | Existing SKU = update that variant |
| `product` | yes | Sourdough loaf | |
| `variant` | yes | 800g single | |
| `unit` | yes | each | One of the units above |
| `price_ex_gst` | yes | 6.50 | `$` and `,` are fine; max 2 decimals |
| `gst` | yes | no | yes/no, y/n, true/false, 1/0 |
| `category` | yes | Breads/Loaves | A path, up to 3 levels; missing levels are created |
| `pack_size` | no | 6 | Blank = 1 |
| `extra_categories` | no | Best sellers;Dietary/Vegan | Other categories it shows in, separated by `;`. Blank = none |
| `supplier` | no | Sonoma Bakery | Created if new; blank = no supplier |
| `description` | no | | Plain text. Replaces the formatted description **only if the words changed**, so importing an unchanged export keeps bold, lists and links |
| `active` | no | yes | Blank = yes |
| `cutoff_days_before` + `cutoff_time` | no | 1 + 14:00 | Both or neither; blank = use category/default |

Rules:
- **Preview first, then commit the same file.** Commit re-checks everything.
- **All or nothing.** One bad row and nothing is saved; errors list row number (as in Excel),
  column and message.
- **Columns left out aren't touched.** A blank cell in an included optional column clears it.
- Rows for the same product must agree on category, supplier and description.
- An archived SKU must be restored before importing it.
- The plan limit is checked for the whole file before anything is saved.
- Safety: `.xlsx` or `.csv` only (see docs/modules/common.md), 2 MB and 5,000 rows max, 30 uploads
  per user per hour, and **cells starting with `= + - @` are refused** so a file can't plant
  spreadsheet formulas ("CSV injection").
- Each import writes one `catalog.import` audit entry with the counts and the `source`.

### Importing a B2B Wave export (`catalog/b2bwave.py`)

For wholesalers moving from B2B Wave: in B2B Wave, Products → Export, then here Products →
Import → **"B2B Wave export"** (form field `source=b2bwave`; `include_inactive=yes` also brings
in switched-off products, hidden). Each export row is turned into a row of our template, so the
preview, every check, the plan limit and the all-or-nothing save are exactly the same.

| B2B Wave column | Becomes |
|---|---|
| `product_sku`, `product_name` | SKU, product name |
| First price column (between `product_desc` and `product_tax`) | Base price. Other price lists are ignored |
| `product_tax` | Taxable = GST, Non Taxable = GST-free |
| `category_path` `A/B/C` | The same category tree (missing levels created) |
| `extra_categories` `A/B;C` | The product's extra categories |
| Name ending "Box of 12" (box, pack, tray, bag, case, crate, carton, tub, bucket) | Variant "Box of 12", unit box, pack 12. Otherwise "Each" |
| `product_desc` (HTML) | Plain text, max 2,000 characters |
| `available_options` + `option_values_…` | Product options ("Select Loaf Cut Size" → "Loaf Cut Size") |
| `product_active` = 0 | Skipped (or hidden, if asked) |
| `is_private` = 1 | Imported hidden |

The preview's `notes` list what was changed or left out: switched-off products skipped,
private products hidden, repeated SKUs (the active row is kept), options exported as "all"
(add them by hand), shortened descriptions, and repeated names (the later one becomes
"Name (SKU)"). Photos, stock text, min/max quantities and customer access aren't imported.

Limits for B2B Wave files only: 10 MB, 200 columns, 120 MB unzipped (their HTML
descriptions make big exports: 2,200 products ≈ 55 MB unzipped). Rows are streamed.

## Tests

`pytest catalog` (119 tests):
- database rules
- the cutoff fallback and Sydney/daylight-saving lock times
- admin create, update, archive and restore, search
- duplicates, plan limits, the 2FA requirement, café and signed-out access
- **tenant isolation**: lists, 404s, and refusing another wholesaler's category or supplier id
- café browsing (hidden items, nothing internal leaked, pending cafés blocked)
- product options are tested with ordering in `orders/tests/test_options.py`
- CSV import: preview, commit, updates, every row error, all-or-nothing, the plan limit,
  file checks, encodings, isolation
- B2B Wave import (`test_b2bwave_import.py`): column mapping, notes, switched-off and private
  products, re-import unchanged, wrong file refused, formulas, plan limit, isolation
- the admin product list's query count stays flat (no query per product)

The default-cutoff endpoint is tested in `tenants/tests/test_ordering_settings.py`.
