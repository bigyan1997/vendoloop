"""Price list CSV import: check the whole file, show a preview, then save it all or nothing.

Columns: sku, price_ex_gst, and optionally min_qty (blank or missing = 1).

Rules, in plain words:
- Each SKU in the file ends up with exactly the breaks the file gives it. One row per break:
  "BRD-SD-800, 4.50" and "BRD-SD-800, 4.10, 10" mean 1+ at $4.50 and 10+ at $4.10.
- SKUs not in the file keep their prices on this list.
- A row with a blank price takes that SKU off the list (it must be its only row).
- Any error anywhere means nothing is saved. The preview lists every problem by row number.
"""

from collections import defaultdict
from dataclasses import dataclass, field

from django.db.models.functions import Lower

from common import csv_files
from common.csv_files import ImportFileError  # noqa: F401  (views catch it from here)

from .models import PriceList, PriceListItem
from .services import VariantBreaks, set_breaks

REQUIRED = ["sku", "price_ex_gst"]
COLUMNS = REQUIRED + ["min_qty"]
TEMPLATE_ROWS = {"sku": "BRD-SD-800", "price_ex_gst": "4.50", "min_qty": "1"}
MAX_ERRORS_SHOWN = 200
MAX_MIN_QTY = 100_000


@dataclass
class Plan:
    rows: int = 0
    errors: list = field(default_factory=list)
    changes: list = field(default_factory=list)  # VariantBreaks to save
    added: int = 0
    updated: int = 0
    removed: int = 0
    unchanged: int = 0

    @property
    def can_import(self) -> bool:
        return not self.errors

    def summary(self) -> dict:
        return {
            "rows": self.rows,
            "can_import": self.can_import,
            "errors": self.errors[:MAX_ERRORS_SHOWN],
            "error_count": len(self.errors),
            "variants_added": self.added,
            "variants_updated": self.updated,
            "variants_removed": self.removed,
            "variants_unchanged": self.unchanged,
        }


def template_csv() -> str:
    return csv_files.template(COLUMNS, TEMPLATE_ROWS)


def template_xlsx() -> bytes:
    return csv_files.template_xlsx(COLUMNS, TEMPLATE_ROWS, sheet="Prices")


def _variants_by_sku(tenant, skus):
    # Asked for through catalog's selector, not catalog's models (module boundary rule).
    from catalog.selectors import variants_for_admin

    rows = (
        variants_for_admin(tenant)
        .annotate(sku_lower=Lower("sku"))
        .filter(sku_lower__in=[s.lower() for s in skus])
    )
    return {v.sku.lower(): v for v in rows}


def build_plan(price_list: PriceList, cells_list: list[dict]) -> Plan:
    plan = Plan(rows=len(cells_list))
    errors = plan.errors
    by_sku: dict[str, list] = defaultdict(list)  # lower sku -> [(row, min_qty, price|None)]

    for cells in cells_list:
        number = cells["_row"]
        sku = csv_files.text(cells, "sku", errors, number, max_length=64)
        price_text = cells.get("price_ex_gst", "")
        price = None
        if price_text:
            try:
                price = csv_files.decimal(price_text, places=2)
            except ValueError:
                errors.append(csv_files.error(number, "price_ex_gst", "Enter a price like 4.50."))
                continue
        qty_text = cells.get("min_qty", "") or "1"
        if not qty_text.isdigit() or not 1 <= int(qty_text) <= MAX_MIN_QTY:
            errors.append(csv_files.error(number, "min_qty", "Enter a whole number, 1 or more."))
            continue
        if sku:
            by_sku[sku.lower()].append((number, int(qty_text), price))

    variants = _variants_by_sku(price_list.tenant, by_sku.keys())
    current = defaultdict(set)
    for item in PriceListItem.objects.for_tenant(price_list.tenant).filter(
        price_list=price_list, variant__in=variants.values()
    ):
        current[item.variant_id].add((item.min_qty, item.price))

    for sku, rows in by_sku.items():
        first_row = rows[0][0]
        variant = variants.get(sku)
        if variant is None:
            errors.append(csv_files.error(first_row, "sku", "No product has this SKU."))
            continue
        if variant.archived_at is not None:
            errors.append(csv_files.error(first_row, "sku", "This variant is archived."))
            continue
        removing = [r for r in rows if r[2] is None]
        if removing and len(rows) > 1:
            errors.append(
                csv_files.error(
                    removing[0][0], "price_ex_gst", "A blank price removes the SKU; use one row."
                )
            )
            continue
        quantities = [r[1] for r in rows]
        if len(set(quantities)) != len(quantities):
            errors.append(csv_files.error(rows[1][0], "min_qty", "Same SKU and min_qty twice."))
            continue
        wanted = set() if removing else {(qty, price) for _, qty, price in rows}
        before = current[variant.pk]
        if wanted == before:
            plan.unchanged += 1
            continue
        if not wanted:
            plan.removed += 1
        elif not before:
            plan.added += 1
        else:
            plan.updated += 1
        plan.changes.append(VariantBreaks(variant, sorted(wanted)))
    return plan


def preview(price_list: PriceList, upload) -> dict:
    return build_plan(price_list, read_file(upload)).summary()


def commit(request, price_list: PriceList, upload) -> dict:
    plan = build_plan(price_list, read_file(upload))
    if plan.can_import and plan.changes:
        set_breaks(request, price_list, plan.changes)
    return plan.summary()


def read_file(upload) -> list[dict]:
    return csv_files.read_rows(upload, required=REQUIRED, columns=COLUMNS, noun="prices")
