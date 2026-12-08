"""Product CSV import: check the whole file, show a preview, then save it all or nothing.

One row = one variant. Rows that share a product name become one product.

Rules, in plain words:
- A row whose SKU already exists updates that variant (and its product). New SKUs are added.
- Optional columns you leave out of the file aren't touched. If a column is there and a cell
  is blank, that value is cleared (e.g. no supplier, no own cutoff).
- Categories and suppliers named in the file are created if they don't exist yet. A category
  can be a path, "Breads/Loaves/Sourdough" (up to 3 levels); missing levels are created.
- extra_categories (optional): other categories the product also shows in, separated by ";".
- Any error anywhere means nothing is saved. The preview lists every problem by row number.
- Text cells starting with = + - @ are refused, so a file can't smuggle in spreadsheet
  formulas that run when someone opens an export later ("CSV injection").
- source="b2bwave": a B2B Wave export, converted row by row first (catalog/b2bwave.py). It
  also brings product options; our own template doesn't touch them.
"""

import re
from dataclasses import dataclass, field
from datetime import time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models.functions import Lower

from accounts import audit
from common import csv_files
from common.richtext import doc_from_text, plain_text
from tenants.entitlements import within_limit
from tenants.models import MAX_CUTOFF_DAYS, Tenant

from . import b2bwave
from .models import MAX_CATEGORY_DEPTH, Category, Product, Supplier, Unit, Variant, validate_sku
from .services import description_fields

MAX_ERRORS_SHOWN = 200

REQUIRED = ["sku", "product", "variant", "unit", "price_ex_gst", "gst", "category"]
OPTIONAL = [
    "pack_size",
    "extra_categories",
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
    "category": "Breads/Loaves",
    "pack_size": "1",
    "extra_categories": "Best sellers",
    "supplier": "Sonoma Bakery",
    "description": "Naturally leavened, baked fresh daily.",
    "active": "yes",
    "cutoff_days_before": "1",
    "cutoff_time": "14:00",
}

YES = {"yes", "y", "true", "1"}
NO = {"no", "n", "false", "0"}


ImportFileError = csv_files.ImportFileError  # the views catch it as importer.ImportFileError


@dataclass
class Row:
    number: int  # spreadsheet row number (the header is row 1)
    sku: str
    product: str
    variant: dict
    category: tuple  # the path, e.g. ("Breads", "Loaves")
    extra_categories: list | None  # paths; None = column not in the file
    supplier: str | None  # None = column not in the file
    description: str | None
    options: list | None = None  # None = not in the file (our template): left as they are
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
    notes: dict | None = None  # what a B2B Wave conversion left out or changed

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
            "notes": self.notes,
        }


def template_csv() -> str:
    return csv_files.template(COLUMNS, TEMPLATE_EXAMPLE)


def template_xlsx() -> bytes:
    return csv_files.template_xlsx(COLUMNS, TEMPLATE_EXAMPLE, sheet="Products")


# --- Reading the file -----------------------------------------------------------------------


def read_file(upload) -> list[dict]:
    """Uploaded file -> list of {column: cell} with lower-case column names."""
    return csv_files.read_rows(upload, required=REQUIRED, columns=COLUMNS, noun="products")


# --- Checking each row ----------------------------------------------------------------------


_text = csv_files.text
_error = csv_files.error


def _decimal(value: str, *, places: int) -> Decimal:
    return csv_files.decimal(value, places=places)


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
        category=_category_path(
            _text(cells, "category", errors, number, max_length=250), errors, number, "category"
        ),
        extra_categories=(
            _extra_paths(cells, errors, number) if "extra_categories" in has else None
        ),
        supplier=(
            _text(cells, "supplier", errors, number, max_length=120, required=False)
            if "supplier" in has
            else None
        ),
        # Tidied the same way the app stores it, so an unchanged description compares equal.
        description=(
            plain_text(
                doc_from_text(
                    _text(cells, "description", errors, number, max_length=2000, required=False)
                )
            )
            if "description" in has
            else None
        ),
        options=cells.get("_options"),
    )


def _path(text: str) -> tuple:
    return tuple(" ".join(part.split()) for part in text.split("/") if part.strip())


def _category_path(text: str, errors, number, column) -> tuple:
    parts = _path(text)
    if len(parts) > MAX_CATEGORY_DEPTH:
        errors.append(
            _error(
                number, column, "Categories go 3 levels deep at most, e.g. Breads/Loaves/Sourdough."
            )
        )
    elif any(len(part) > 80 for part in parts):
        errors.append(_error(number, column, "Each category name is 80 characters at most."))
    elif any(";" in part for part in parts) and column == "category":
        errors.append(
            _error(number, column, "One category here; extra ones go in extra_categories.")
        )
    return parts


def _extra_paths(cells, errors, number) -> list:
    text = _text(cells, "extra_categories", errors, number, max_length=1000, required=False)
    paths, seen = [], set()
    for chunk in text.split(";"):
        path = _category_path(chunk, errors, number, "extra_categories")
        if path and _key(path) not in seen:
            seen.add(_key(path))
            paths.append(path)
    return paths


def _key(path: tuple) -> tuple:
    return tuple(part.lower() for part in path)


def _show(path: tuple) -> str:
    return " / ".join(path)


class _Tree:
    """The wholesaler's categories by path, creating missing levels on commit."""

    def __init__(self, tenant: Tenant):
        self.tenant = tenant
        self.by_key = {}
        for category in Category.objects.for_tenant(tenant).select_related("parent__parent"):
            names = [c.name for c in reversed(category.ancestors())] + [category.name]
            self.by_key[_key(tuple(names))] = category

    def missing(self, path: tuple) -> list:
        """The levels of this path that don't exist yet, shown as paths."""
        return [
            _show(path[:i]) for i in range(1, len(path) + 1) if _key(path[:i]) not in self.by_key
        ]

    def note(self, path: tuple) -> None:
        """Pretend the path exists (planning), so it's listed as new only once."""
        for i in range(1, len(path) + 1):
            self.by_key.setdefault(_key(path[:i]), None)

    def get(self, path: tuple):
        return self.by_key.get(_key(path))

    def ensure(self, path: tuple) -> Category:
        parent = None
        for i in range(1, len(path) + 1):
            category = self.by_key.get(_key(path[:i]))
            if category is None:
                category = self.by_key[_key(path[:i])] = Category.objects.create(
                    tenant=self.tenant, name=path[i - 1], parent=parent
                )
            parent = category
        return parent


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
        .select_related("product__category__parent__parent", "product__supplier")
        .prefetch_related("product__extra_categories__parent__parent")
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
                ("category", _key(first.category), _key(row.category)),
                (
                    "extra_categories",
                    sorted(map(_key, first.extra_categories or [])),
                    sorted(map(_key, row.extra_categories or [])),
                ),
                ("supplier", (first.supplier or "").lower(), (row.supplier or "").lower()),
                ("description", first.description or "", row.description or ""),
                ("options", str(first.options), str(row.options)),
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
    tree = _Tree(tenant)
    suppliers = {s.name.lower() for s in Supplier.objects.for_tenant(tenant).only("name")}
    for group in groups.values():
        for row in group:
            for path in [row.category, *(row.extra_categories or [])]:
                if path:
                    plan.new_categories.extend(tree.missing(path))
                    tree.note(path)
            name = row.supplier or ""
            if name and name.lower() not in suppliers:
                suppliers.add(name.lower())
                plan.new_suppliers.append(name)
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


def _category_key(category: Category) -> tuple:
    return _key(tuple([c.name for c in reversed(category.ancestors())] + [category.name]))


def _product_changes(row: Row) -> bool:
    product = row.existing.product
    if product.name != row.product or _category_key(product.category) != _key(row.category):
        return True
    if row.extra_categories is not None:
        current = sorted(_category_key(c) for c in product.extra_categories.all())
        wanted = sorted({_key(p) for p in row.extra_categories} - {_key(row.category)})
        if current != wanted:
            return True
    if row.supplier is not None:
        current = product.supplier.name.lower() if product.supplier else ""
        if current != row.supplier.lower():
            return True
    if row.options is not None and product.options != row.options:
        return True
    return row.description is not None and product.description != row.description


# --- Saving ---------------------------------------------------------------------------------


SOURCES = ("vendoloop", "b2bwave")


def _plan(tenant: Tenant, upload, source: str, include_inactive: bool) -> tuple[Plan, list]:
    if source == "b2bwave":
        cells_list, notes = b2bwave.read(upload, include_inactive=include_inactive)
        plan, rows = build_plan(tenant, cells_list)
        plan.notes = notes.summary()
        return plan, rows
    return build_plan(tenant, read_file(upload))


def preview(tenant: Tenant, upload, *, source="vendoloop", include_inactive=False) -> dict:
    plan, _ = _plan(tenant, upload, source, include_inactive)
    return plan.summary()


@transaction.atomic
def commit(request, tenant: Tenant, upload, *, source="vendoloop", include_inactive=False) -> dict:
    """Re-checks everything (the file may differ from the preview), then saves all of it."""
    tenant = Tenant.objects.select_for_update().get(pk=tenant.pk)  # one import at a time
    plan, rows = _plan(tenant, upload, source, include_inactive)
    if not plan.can_import:
        return plan.summary()

    tree = _Tree(tenant)
    suppliers = {s.name.lower(): s for s in Supplier.objects.for_tenant(tenant)}
    by_id: dict[int, Product] = {}  # products already created/updated in this import
    by_name: dict[str, Product] = {}
    for row in rows:
        category = tree.ensure(row.category)
        product_data = {"name": row.product, "category": category}
        if row.options is not None:
            product_data["options"] = row.options
        if row.supplier is not None:
            supplier = None
            if row.supplier:
                supplier = suppliers.get(row.supplier.lower())
                if supplier is None:
                    supplier = suppliers[row.supplier.lower()] = Supplier.objects.create(
                        tenant=tenant, name=row.supplier
                    )
            product_data["supplier"] = supplier
        if row.existing is not None:
            product = by_id.get(row.existing.product_id, row.existing.product)
        else:
            product = by_name.get(row.product.lower()) or (
                Product.objects.for_tenant(tenant)
                .filter(archived_at__isnull=True, name__iexact=row.product)
                .first()
            )
        # A new description from the file replaces the formatted one, but only when the words
        # really changed: importing an unchanged export keeps bold, lists and links.
        if row.description is not None and (
            product is None or product.description != row.description
        ):
            product_data.update(description_fields(text=row.description))
        if product is None:
            product = Product.objects.create(tenant=tenant, **product_data)
        elif product.pk not in by_id and any(
            getattr(product, k) != v for k, v in product_data.items()
        ):
            for k, v in product_data.items():
                setattr(product, k, v)
            product.save()
        if row.extra_categories is not None and product.pk not in by_id:
            extra = [tree.ensure(path) for path in row.extra_categories]
            product.extra_categories.set([c for c in extra if c.pk != category.pk])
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
        source=source,
        **{k: v for k, v in summary.items() if k not in ("errors", "can_import", "notes")},
    )
    # TODO(phase1): clear cached prices for the changed variants once pricing caches them.
    return {**summary, "imported": True}
