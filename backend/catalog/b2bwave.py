"""Importing a B2B Wave product export, as it comes out of B2B Wave.

Wholesalers moving from B2B Wave download "Products → Export" (one row per product) and
upload it here. Each row is turned into a row of our own import (catalog/importer.py), so
every check, the preview and the all-or-nothing save are the same as for our template.

How B2B Wave columns become ours (agreed 08/12/2026):
- product_sku -> SKU. product_name -> product name.
- The first price column (between product_desc and product_tax, e.g. "Wholesale Price
  list") is the base price. Other price columns are ignored: set price lists up here.
- product_tax: "Taxable" -> GST applies, "Non Taxable" -> GST-free.
- category_path "Breads/Loaves/Sourdough" -> the same category tree (up to 3 levels; missing
  levels are created). extra_categories ("Best Sellers;Dietary Requirements/Vegan") -> the
  other categories the product also shows in.
- The size comes from the name: "... - Box of 12" -> variant "Box of 12", unit box, pack 12.
  Otherwise "Each".
- product_desc (HTML) -> plain text, shortened to 2,000 characters if needed.
- Options ("Select Loaf Cut Size" with "Uncut,Thin -14mm") -> product options ("Loaf Cut
  Size"). B2B Wave sometimes exports "all" instead of the choices: those products come in
  without options and are listed, so they can be added by hand.
- Only active products, unless asked for all. Private products (is_private) come in hidden,
  so nobody sees a product meant for some customers only.
- A SKU used twice: the first row (an active one, if any) is kept and the rest listed.
- Two products with the same name (B2B Wave allows it, we don't: names link import rows to
  products): the later one gets its SKU added, "Name (SKU)", and is listed for renaming.
- Photos, stock/availability text, min/max quantities and customer access aren't imported.
"""

import html
import re
from dataclasses import dataclass, field

from django.core.exceptions import ValidationError

from common import csv_files

from . import options as product_options

MAX_FILE_BYTES = 10 * 1024 * 1024  # their exports carry long descriptions
MAX_COLUMNS = 200  # one column per option in the export
# Unzipped: ~25 KB a product with B2B Wave's HTML descriptions (a 2,200-product export is
# ~55 MB). Still capped, and the sheet is streamed row by row, never loaded whole.
MAX_UNZIPPED_BYTES = 120 * 1024 * 1024
MAX_DESCRIPTION = 2000
REQUIRED = ["product_sku", "product_name", "category_path", "product_desc", "product_tax"]
FORMULA_START = tuple(csv_files.FORMULA_START)

PACK = re.compile(r"\b(box|pack|tray|bag|case|crate|carton|tub|bucket)\s+of\s+(\d{1,4})\b", re.I)
UNITS = {
    "box": "box",
    "pack": "pack",
    "tray": "tray",
    "bag": "bag",
    "case": "case",
    "crate": "case",
}


@dataclass
class Notes:
    """What the conversion left out or changed, shown with the preview."""

    skipped_inactive: int = 0
    hidden_private: list = field(default_factory=list)
    duplicate_skus: list = field(default_factory=list)
    options_to_add: list = field(default_factory=list)
    descriptions_shortened: int = 0
    renamed: list = field(default_factory=list)

    def summary(self) -> dict:
        return {
            "skipped_inactive": self.skipped_inactive,
            "hidden_private": self.hidden_private[:200],
            "duplicate_skus": self.duplicate_skus[:200],
            "options_to_add": self.options_to_add[:300],
            "descriptions_shortened": self.descriptions_shortened,
            "renamed": self.renamed[:200],
        }


def read(upload, *, include_inactive: bool) -> tuple[list[dict], Notes]:
    """The export -> rows for catalog/importer.py (same keys as our template), plus notes."""
    header, records = csv_files.read_table(
        upload,
        max_bytes=MAX_FILE_BYTES,
        max_columns=MAX_COLUMNS,
        max_unzipped=MAX_UNZIPPED_BYTES,
    )
    if not header or not any(header):
        raise csv_files.ImportFileError("The file is empty.")
    headers = [(h or "").strip().lower() for h in header]
    missing = [c for c in REQUIRED if c not in headers]
    if missing:
        raise csv_files.ImportFileError(
            "This doesn't look like a B2B Wave product export "
            f"(missing {', '.join(missing)}). In B2B Wave: Products, Export."
        )
    start, end = headers.index("product_desc") + 1, headers.index("product_tax")
    if start >= end:
        raise csv_files.ImportFileError(
            "No price column found (it sits between product_desc and product_tax)."
        )
    price_column = headers[start]

    notes = Notes()
    raw_rows = []
    for number, values in records:
        if len(raw_rows) >= csv_files.MAX_ROWS:
            raise csv_files.ImportFileError(f"Too many rows (max {csv_files.MAX_ROWS}).")
        cells = {h: (v or "").strip() for h, v in zip(headers, values, strict=False) if h}
        if any(cells.values()):
            cells["_row"] = number
            raw_rows.append(cells)
    if not raw_rows:
        raise csv_files.ImportFileError("The file has a header but no products.")

    kept = _without_duplicate_skus(raw_rows, notes)
    rows = []
    for cells in kept:
        active = cells.get("product_active", "1") != "0"
        if not active and not include_inactive:
            notes.skipped_inactive += 1
            continue
        rows.append(_convert(cells, price_column, active, notes))
    _unique_names(rows, notes)
    if not rows:
        raise csv_files.ImportFileError(
            "Every product in this file is switched off in B2B Wave. Tick “Include products "
            "that are switched off” to bring them in hidden."
        )
    return rows, notes


def _unique_names(rows: list[dict], notes: Notes) -> None:
    seen = set()
    for row in rows:
        name = row["product"]
        if name.lower() in seen and row["sku"]:
            row["product"] = f"{name} ({row['sku']})"
            notes.renamed.append({"row": row["_row"], "from": name, "to": row["product"]})
        seen.add(row["product"].lower())


def _without_duplicate_skus(rows: list[dict], notes: Notes) -> list[dict]:
    by_sku: dict[str, dict] = {}
    for cells in rows:
        sku = cells.get("product_sku", "").lower()
        if not sku:
            by_sku[f"_row{cells['_row']}"] = cells  # the importer reports the missing SKU
            continue
        first = by_sku.get(sku)
        if first is None:
            by_sku[sku] = cells
            continue
        # Keep an active one over a switched-off one; otherwise the first.
        if first.get("product_active") == "0" and cells.get("product_active") != "0":
            by_sku[sku], cells = cells, first
        notes.duplicate_skus.append(
            {"row": cells["_row"], "sku": cells["product_sku"], "name": cells["product_name"]}
        )
    return sorted(by_sku.values(), key=lambda c: c["_row"])


def _convert(cells: dict, price_column: str, active: bool, notes: Notes) -> dict:
    name = " ".join(cells.get("product_name", "").split())
    variant, unit, pack = _size(name)
    private = cells.get("is_private") == "1"
    if private:
        notes.hidden_private.append(name)
    return {
        "_row": cells["_row"],
        "sku": cells.get("product_sku", ""),
        "product": name,
        "variant": variant,
        "unit": unit,
        "pack_size": pack,
        "price_ex_gst": cells.get(price_column, ""),
        "gst": _gst(cells.get("product_tax", "")),
        "category": _category(cells.get("category_path", "")),
        "extra_categories": cells.get("extra_categories", ""),
        "description": _description(cells.get("product_desc", ""), notes),
        "active": "yes" if active and not private else "no",
        "_options": _options(cells, name, notes),
    }


def _size(name: str) -> tuple[str, str, str]:
    """(variant name, unit, pack size) from the product name."""
    match = PACK.search(name)
    if match:
        word, count = match[1].lower(), match[2]
        return f"{word.capitalize()} of {count}", UNITS.get(word, "pack"), count
    return "Each", "each", "1"


def _gst(value: str) -> str:
    value = value.strip().lower()
    if value == "taxable":
        return "yes"
    if value in ("non taxable", "non-taxable", "nontaxable", "gst free", "gst-free"):
        return "no"
    return value  # anything else: the importer says "Enter yes or no" for that row


def _category(path: str) -> str:
    return path if any(p.strip() for p in path.split("/")) else "Uncategorised"


def _description(value: str, notes: Notes) -> str:
    """B2B Wave's HTML description as plain text, one paragraph per line."""
    text = re.sub(r"(?i)<\s*(br|/p|/div|/li|/h\d)\s*/?>", "\n", value)
    text = re.sub(r"(?i)<\s*/?\s*(td|th|tr|table|ul|ol|p|div|li|h\d)\b[^>]*>", "\n", text)
    text = re.sub(r"<[^>]*>", "", text)  # inline tags (b, i, span...) just disappear
    text = html.unescape(text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    text = "\n".join(line for line in lines if line).lstrip("".join(FORMULA_START) + " ")
    if len(text) > MAX_DESCRIPTION:
        notes.descriptions_shortened += 1
        text = text[: MAX_DESCRIPTION - 1].rsplit(" ", 1)[0] + "…"
    return text


def _options(cells: dict, name: str, notes: Notes) -> list[dict]:
    wanted = [o.strip() for o in cells.get("available_options", "").split(";") if o.strip()]
    found = []
    for option in wanted:
        raw = cells.get(f"option_values_{option.lower()}", "")
        choices = [c.strip() for c in raw.split(",") if c.strip()]
        label = re.sub(r"(?i)^select\s+", "", option).strip() or option
        label = label[:1].upper() + label[1:]
        if len(choices) < 2 or [c.lower() for c in choices] == ["all"]:
            notes.options_to_add.append({"product": name, "option": label})
            continue
        found.append({"name": label, "choices": choices})
    try:
        return product_options.clean_definition(found)
    except ValidationError:
        notes.options_to_add.extend({"product": name, "option": o["name"]} for o in found)
        return []
