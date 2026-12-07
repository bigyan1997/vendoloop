"""Reading an uploaded CSV safely. Used by every CSV import (catalog, pricing).

- .csv only, 2 MB and 5,000 rows at most, no binary content.
- UTF-8 (with or without Excel's BOM), falling back to the Windows encoding older Excel uses.
- Column names are matched ignoring case; missing, unknown or repeated columns are refused.
- Text cells starting with = + - @ are refused by `text()`, so a file can't smuggle in
  spreadsheet formulas that run when someone opens an export later ("CSV injection").
"""

import csv
import io
import re
from decimal import Decimal

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5000
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


class ImportFileError(Exception):
    """The file as a whole can't be read (wrong type, too big, missing columns...)."""


def read_csv(upload, *, required: list[str], columns: list[str], noun: str) -> list[dict]:
    """Uploaded file -> list of {column: cell} with lower-case column names.

    Each row also gets "_row": its spreadsheet row number (the header is row 1).
    `noun` names what the rows are, for the "no rows" message ("products", "prices").
    """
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
    missing = [c for c in required if c not in headers]
    if missing:
        raise ImportFileError(f"Missing column(s): {', '.join(missing)}. Download the template.")
    unknown = [h for h in headers if h and h not in columns]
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
        raise ImportFileError(f"The file has a header but no {noun}.")
    return rows


def template(columns: list[str], example: dict) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns)
    writer.writeheader()
    writer.writerow(example)
    return out.getvalue()


def error(row: int, column: str, message: str) -> dict:
    return {"row": row, "column": column, "message": message}


def text(cells, column, errors, number, *, max_length, required=True) -> str:
    value = cells.get(column, "")
    if not value:
        if required:
            errors.append(error(number, column, "Required."))
        return value
    if value.startswith(FORMULA_START):
        errors.append(error(number, column, "Can't start with = + - or @."))
    if len(value) > max_length:
        errors.append(error(number, column, f"Too long (max {max_length} characters)."))
    return value


def decimal(value: str, *, places: int) -> Decimal:
    """ "$1,234.50" -> Decimal("1234.50"). Raises ValueError for anything else."""
    value = value.replace("$", "").replace(",", "").strip()
    if not re.fullmatch(rf"\d+(\.\d{{1,{places}}})?", value):
        raise ValueError
    return Decimal(value)
