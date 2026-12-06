"""Product CSV import: check the whole file, show a preview, then save it all or nothing.

One row = one variant. Rows that share a product name become one product.

Rules, in plain words:
- A row whose SKU already exists updates that variant (and its product). New SKUs are added.
- Optional columns you leave out of the file aren't touched. If a column is there and a cell
  is blank, that value is cleared (e.g. no supplier, no own cutoff).
- Categories and suppliers named in the file are created if they don't exist yet.
- Any error anywhere means nothing is saved. The preview lists every problem by row number.
- Text cells starting with = + - @ are refused, so a file can't smuggle in spreadsheet
  formulas that run when someone opens an export later ("CSV injection").
"""

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Lower

from accounts import audit
from tenants.entitlements import within_limit
from tenants.models import MAX_CUTOFF_DAYS, Tenant

from .models import Category, Product, Supplier, Unit, Variant, validate_sku

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
MAX_ERRORS_SHOWN = 200

REQUIRED = ["sku", "product", "variant", "unit", "price_ex_gst", "gst", "category"]
OPTIONAL = [
    "pack_size",
    "supplier",
    "description",
    "active",
    "cutoff_days_before",
    "cutoff_time",
]
COLUMNS = REQUIRED + OPTIONAL
TEMPLATE_EXAMPLE = {
    "sku": "BRD-SD-800",
    "product": "Sourdough loaf",
    "variant": "800g single",
    "unit": "each",
    "price_ex_gst": "6.50",
    "gst": "no",
    "category": "Bread",
    "pack_size": "1",
    "supplier": "Sonoma Bakery",
    "description": "Naturally leavened, baked fresh daily.",
    "active": "yes",
    "cutoff_days_before": "1",
    "cutoff_time": "14:00",
}

FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0"}


class ImportFileError(Exception):
    """The file as a whole can't be read (wrong type, too big, missing columns...)."""


@dataclass
class Row:
    number: int  # spreadsheet row number (the header is row 1)
    sku: str
    product: str
    variant: dict
    category: str
    supplier: str | None  # None = column not in the file
    description: str | None
    existing: Variant | None = None


@dataclass
class Plan:
    """What the import would do. The preview shows it; commit carries it out."""

    rows: int = 0
    errors: list = field(default_factory=list)
    new_products: list = field(default_factory=list)
    updated_products: set = field(default_factory=set)
    new_variants: int = 0
    updated_variants: int = 0
    unchanged_variants: int = 0
    new_categories: list = field(default_factory=list)
    new_suppliers: list = field(default_factory=list)
    limit_message: str = ""

    @property
    def can_import(self) -> bool:
        return not self.errors and not self.limit_message

    def summary(self) -> dict:
        return {
            "rows": self.rows,
            "can_import": self.can_import,
            "errors": self.errors[:MAX_ERRORS_SHOWN],
            "error_count": len(self.errors),
            "limit_message": self.limit_message,
            "products_created": len(self.new_products),
            "products_updated": len(self.updated_products),
            "variants_created": self.new_variants,
            "variants_updated": self.updated_variants,
            "variants_unchanged": self.unchanged_variants,
            "categories_created": self.new_categories,
            "suppliers_created": self.new_suppliers,
        }


def template_csv() -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerow(TEMPLATE_EXAMPLE)
    return out.getvalue()


# --- Reading the file -----------------------------------------------------------------------


def read_file(upload) -> list[dict]:
    """Uploaded file -> list of {column: cell} with lower-case column names."""
    if not upload.name.lower().endswith(".csv"):
        raise ImportFileError("Upload a .csv file. In Excel: File > Save As > CSV UTF-8.")
    if upload.size > MAX_FILE_BYTES:
        raise ImportFileError("The file is over 2 MB. Split it into smaller files.")
    raw = upload.read(MAX_FILE_BYTES + 1)
    if b"\x00" in raw:
        raise ImportFileError("That doesn't look like a CSV file.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Older Excel on Windows saves "CSV" in this encoding.
        text = raw.decode("cp1252", errors="replace")
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not reader.fieldnames:
        raise ImportFileError("The file is empty.")
    headers = [(h or "").strip().lower() for h in reader.fieldnames]
    missing = [c for c in REQUIRED if c not in headers]
    if missing:
        raise ImportFileError(f"Missing column(s): {', '.join(missing)}. Download the template.")
    unknown = [h for h in headers if h and h not in COLUMNS]
    if unknown:
        raise ImportFileError(f"Unknown column(s): {', '.join(unknown)}.")
    if len(set(headers)) != len(headers):
        raise ImportFileError("A column appears twice.")
    rows = []
    try:
        for record in reader:
            if len(rows) >= MAX_ROWS:
                raise ImportFileError(f"Too many rows (max {MAX_ROWS}). Split the file.")
            values = list(record.values())
            if any(isinstance(v, list) for v in values):
                raise ImportFileError(
                    f"Row {reader.line_num} has more cells than there are columns."
                )
            cells = {h: (v or "").strip() for h, v in zip(headers, values, strict=True)}
            if any(cells.values()):  # skip fully blank lines
                cells["_row"] = reader.line_num
                rows.append(cells)
    except csv.Error as error:
        raise ImportFileError(f"The file couldn't be read as CSV ({error}).") from error
    if not rows:
        raise ImportFileError("The file has a header but no products.")
    return rows


# --- Checking each row ----------------------------------------------------------------------


def _text(cells, column, errors, number, *, max_length, required=True):
    value = cells.get(column, "")
    if not value:
        if required:
            errors.append(_error(number, column, "Required."))
        return value
    if value.startswith(FORMULA_START):
        errors.append(_error(number, column, "Can't start with = + - or @."))
    if len(value) > max_length:
        errors.append(_error(number, column, f"Too long (max {max_length} characters)."))
    return value


def _error(row, column, message):
    return {"row": row, "column": column, "message": message}


def _decimal(value: str, *, places: int) -> Decimal:
    value = value.replace("$", "").replace(",", "").strip()
    if not re.fullmatch(rf"\d+(\.\d{{1,{places}}})?", value):
        raise ValueError
    return Decimal(value)


def _yes_no(value: str) -> bool:
    if value.lower() in YES:
        return True
    if value.lower() in NO:
        return False
    raise ValueError


def _check_row(cells: dict, has: set, errors: list) -> Row:
    number = cells["_row"]
    sku = _text(cells, "sku", errors, number, max_length=64)
    if sku:
        try:
            validate_sku(sku)
        except ValidationError as error:
            errors.append(_error(number, "sku", error.messages[0]))
    variant = {
        "sku": sku,
        "name": _text(cells, "variant", errors, number, max_length=100),
    }
    unit = cells.get("unit", "").lower()
    if unit in Unit.values:
        variant["unit"] = unit
    else:
        errors.append(_error(number, "unit", f"Use one of: {', '.join(Unit.values)}."))
    try:
        variant["base_price"] = _decimal(cells.get("price_ex_gst", ""), places=2)
    except ValueError:
        errors.append(_error(number, "price_ex_gst", "Enter a price like 6.50 (ex GST)."))
    try:
        variant["gst_applicable"] = _yes_no(cells.get("gst", ""))
    except ValueError:
        errors.append(_error(number, "gst", "Enter yes or no."))
    if "pack_size" in has:
        try:
            pack = _decimal(cells["pack_size"] or "1", places=3)
            if pack <= 0:
                raise ValueError
            variant["pack_size"] = pack
        except ValueError:
            errors.append(_error(number, "pack_size", "Enter a number above 0, e.g. 6 or 2.5."))
    if "active" in has:
        try:
            variant["is_active"] = _yes_no(cells["active"] or "yes")
        except ValueError:
            errors.append(_error(number, "active", "Enter yes or no."))
    _check_cutoff(cells, has, variant, errors, number)
    return Row(
        number=number,
        sku=sku,
        product=_text(cells, "product", errors, number, max_length=150),
        variant=variant,
        category=_text(cells, "category", errors, number, max_length=80),
        supplier=(
            _text(cells, "supplier", errors, number, max_length=120, required=False)
            if "supplier" in has
            else None
        ),
        description=(
            _text(cells, "description", errors, number, max_length=2000, required=False)
            if "description" in has
            else None
        ),
    )


def _check_cutoff(cells, has, variant, errors, number):
    if "cutoff_days_before" not in has and "cutoff_time" not in has:
        return
    days, at = cells.get("cutoff_days_before", ""), cells.get("cutoff_time", "")
    if not days and not at:
        variant["cutoff_days_before"] = variant["cutoff_time"] = None
        return
    if not days or not at:
        errors.append(_error(number, "cutoff_time", "Fill in both cutoff columns, or neither."))
        return
    if not days.isdigit() or int(days) > MAX_CUTOFF_DAYS:
        errors.append(_error(number, "cutoff_days_before", f"Enter 0 to {MAX_CUTOFF_DAYS}."))
        return
    match = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", at)
    if not match:
        errors.append(_error(number, "cutoff_time", "Enter a 24-hour time, e.g. 14:00."))
        return
    variant["cutoff_days_before"] = int(days)
    variant["cutoff_time"] = time(int(match[1]), int(match[2]))


# --- Building the plan ----------------------------------------------------------------------


def build_plan(tenant: Tenant, cells_list: list[dict]) -> tuple[Plan, list[Row]]:
    plan = Plan(rows=len(cells_list))
    has = {c for c in COLUMNS if c in cells_list[0]}
    rows = [_check_row(cells, has, plan.errors) for cells in cells_list]

    # SKUs must be unique in the file.
    seen = {}
    for row in rows:
        key = row.sku.lower()
        if key and key in seen:
            plan.errors.append(_error(row.number, "sku", f"Same SKU as row {seen[key]}."))
        seen.setdefault(key, row.number)

    existing = {
        v.sku.lower(): v
        for v in Variant.objects.for_tenant(tenant)
        .annotate(sku_lower=Lower("sku"))
        .filter(sku_lower__in=[k for k in seen if k])
        .select_related("product__category", "product__supplier")
    }
    live_products = {
        p.name.lower(): p
        for p in Product.objects.for_tenant(tenant).filter(archived_at__isnull=True)
    }

    # Group rows into products: an existing SKU's product, else a live product with that
    # name, else a new product.
    groups: dict[tuple, list[Row]] = {}
    for row in rows:
        row.existing = existing.get(row.sku.lower())
        if row.existing is not None and row.existing.archived_at is not None:
            plan.errors.append(
                _error(row.number, "sku", "This SKU is archived. Restore it before importing.")
            )
        if row.existing is not None:
            key = ("id", row.existing.product_id)
        elif row.product.lower() in live_products:
            key = ("id", live_products[row.product.lower()].pk)
        else:
            key = ("new", row.product.lower())
        groups.setdefault(key, []).append(row)

    final_names = {}
    for key, group in groups.items():
        first = group[0]
        for row in group[1:]:
            for label, a, b in (
                ("product", first.product.lower(), row.product.lower()),
                ("category", first.category.lower(), row.category.lower()),
                ("supplier", (first.supplier or "").lower(), (row.supplier or "").lower()),
                ("description", first.description or "", row.description or ""),
            ):
                if a != b:
                    plan.errors.append(
                        _error(
                            row.number,
                            label,
                            f"Doesn't match row {first.number} for " "the same product.",
                        )
                    )
        name = first.product.lower()
        if name and name in final_names:
            plan.errors.append(
                _error(first.number, "product", f"Two products would be called “{first.product}”.")
            )
        final_names[name] = key
        if key[0] == "id":
            other = live_products.get(name)
            if other is not None and other.pk != key[1]:
                plan.errors.append(
                    _error(
                        first.number,
                        "product",
                        f"Another product is already called " f"“{other.name}”.",
                    )
                )

    _plan_changes(tenant, plan, groups)
    return plan, rows


def _plan_changes(tenant, plan, groups):
    categories = {c.name.lower() for c in Category.objects.for_tenant(tenant).only("name")}
    suppliers = {s.name.lower() for s in Supplier.objects.for_tenant(tenant).only("name")}
    for group in groups.values():
        for row in group:
            for name, known, created in (
                (row.category, categories, plan.new_categories),
                (row.supplier or "", suppliers, plan.new_suppliers),
            ):
                if name and name.lower() not in known:
                    known.add(name.lower())
                    created.append(name)
    for key, group in groups.items():
        if key[0] == "new":
            plan.new_products.append(group[0].product)
        for row in group:
            if row.existing is None:
                plan.new_variants += 1
            elif _variant_changes(row.existing, row.variant) or _product_changes(row):
                plan.updated_variants += 1
                plan.updated_products.add(row.existing.product_id)
            else:
                plan.unchanged_variants += 1

    from .selectors import live_product_count

    total = live_product_count(tenant) + len(plan.new_products)
    if plan.new_products and not within_limit(tenant, "products", total):
        limit = tenant.plan.limits.get("products")
        plan.limit_message = (
            f"This file adds {len(plan.new_products)} new products, which would take you to "
            f"{total}. Your plan allows {limit}. Upgrade, or archive products you no longer sell."
        )


def _variant_changes(variant: Variant, data: dict) -> dict:
    return {k: v for k, v in data.items() if getattr(variant, k) != v}


def _product_changes(row: Row) -> bool:
    product = row.existing.product
    if product.name != row.product or product.category.name.lower() != row.category.lower():
        return True
    if row.supplier is not None:
        current = product.supplier.name.lower() if product.supplier else ""
        if current != row.supplier.lower():
            return True
    return row.description is not None and product.description != row.description


# --- Saving ---------------------------------------------------------------------------------


def preview(tenant: Tenant, upload) -> dict:
    plan, _ = build_plan(tenant, read_file(upload))
    return plan.summary()


@transaction.atomic
def commit(request, tenant: Tenant, upload) -> dict:
    """Re-checks everything (the file may differ from the preview), then saves all of it."""
    tenant = Tenant.objects.select_for_update().get(pk=tenant.pk)  # one import at a time
    plan, rows = build_plan(tenant, read_file(upload))
    if not plan.can_import:
        return plan.summary()

    categories = {c.name.lower(): c for c in Category.objects.for_tenant(tenant)}
    suppliers = {s.name.lower(): s for s in Supplier.objects.for_tenant(tenant)}
    by_id: dict[int, Product] = {}  # products already created/updated in this import
    by_name: dict[str, Product] = {}
    for row in rows:
        category = categories.get(row.category.lower())
        if category is None:
            category = categories[row.category.lower()] = Category.objects.create(
                tenant=tenant, name=row.category
            )
        product_data = {"name": row.product, "category": category}
        if row.supplier is not None:
            supplier = None
            if row.supplier:
                supplier = suppliers.get(row.supplier.lower())
                if supplier is None:
                    supplier = suppliers[row.supplier.lower()] = Supplier.objects.create(
                        tenant=tenant, name=row.supplier
                    )
            product_data["supplier"] = supplier
        if row.description is not None:
            product_data["description"] = row.description

        if row.existing is not None:
            product = by_id.get(row.existing.product_id, row.existing.product)
        else:
            product = by_name.get(row.product.lower()) or (
                Product.objects.for_tenant(tenant)
                .filter(archived_at__isnull=True, name__iexact=row.product)
                .first()
            )
        if product is None:
            product = Product.objects.create(tenant=tenant, **product_data)
        elif product.pk not in by_id and any(
            getattr(product, k) != v for k, v in product_data.items()
        ):
            for k, v in product_data.items():
                setattr(product, k, v)
            product.save()
        by_id[product.pk] = by_name[row.product.lower()] = product

        if row.existing is None:
            Variant.objects.create(tenant=tenant, product=product, **row.variant)
        elif _variant_changes(row.existing, row.variant):
            for k, v in row.variant.items():
                setattr(row.existing, k, v)
            row.existing.save()

    summary = plan.summary()
    audit.record(
        "catalog.import",
        tenant=tenant,
        actor=request.user,
        request=request,
        file=upload.name[:100],
        **{k: v for k, v in summary.items() if k not in ("errors", "can_import")},
    )
    # TODO(phase1): clear cached prices for the changed variants once pricing caches them.
    return {**summary, "imported": True}
