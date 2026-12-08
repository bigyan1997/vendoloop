"""Reading an uploaded spreadsheet (CSV or Excel) safely. Used by every import (catalog,
pricing). Both kinds become the same rows, so every rule below applies to both.

- .csv or .xlsx only, 2 MB and 5,000 rows at most.
- CSV: UTF-8 (with or without Excel's BOM), falling back to the Windows encoding older Excel
  uses; no binary content.
- Excel: the first sheet only. Cells are read as the values Excel last saved, never as
  formulas, so nothing in the file runs. The file is unzipped with a size cap (an .xlsx is a
  zip, and a tiny one can expand enormously), and defusedxml blocks XML tricks.
- Column names are matched ignoring case; missing, unknown or repeated columns are refused.
- Text cells starting with = + - @ are refused by `text()`, so a file can't smuggle in
  spreadsheet formulas that run when someone opens an export later ("CSV injection").
"""

import csv
import io
import re
import zipfile
from datetime import date, datetime, time
from decimal import Decimal

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils.exceptions import InvalidFileException

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_UNZIPPED_BYTES = 40 * 1024 * 1024
MAX_COLUMNS = 50
MAX_ROWS = 5000
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class ImportFileError(Exception):
    """The file as a whole can't be read (wrong type, too big, missing columns...)."""


def read_rows(upload, *, required: list[str], columns: list[str], noun: str) -> list[dict]:
    """Uploaded .csv or .xlsx -> list of {column: cell} with lower-case column names.

    Each row also gets "_row": its spreadsheet row number (the header is row 1).
    `noun` names what the rows are, for the "no rows" message ("products", "prices").
    """
    header, records = read_table(upload)
    return _check(header, records, required=required, columns=columns, noun=noun)


def read_table(
    upload,
    *,
    max_bytes: int | None = None,
    max_columns: int | None = None,
    max_unzipped: int | None = None,
):
    """The header and an iterator of (row number, cells), with the file checks above but no
    column rules: for formats we don't control (e.g. another system's export). Limits left
    out are the module's (looked up now, so tests can lower them)."""
    max_bytes = max_bytes or MAX_FILE_BYTES
    name = upload.name.lower()
    if name.endswith(".xls"):
        raise ImportFileError(
            "That's an old Excel file (.xls). Open it in Excel and save as .xlsx."
        )
    if not name.endswith((".csv", ".xlsx")):
        raise ImportFileError("Upload an Excel (.xlsx) or CSV file.")
    if upload.size > max_bytes:
        raise ImportFileError(
            f"The file is over {max_bytes // (1024 * 1024)} MB. Split it into smaller files."
        )
    raw = upload.read(max_bytes + 1)
    if name.endswith(".xlsx"):
        return _xlsx_records(raw, max_columns=max_columns, max_unzipped=max_unzipped)
    return _csv_records(raw)


def _csv_records(raw: bytes):
    if b"\x00" in raw:
        raise ImportFileError("That doesn't look like a CSV file.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        # Older Excel on Windows saves "CSV" in this encoding.
        text = raw.decode("cp1252", errors="replace")
    reader = csv.reader(io.StringIO(text, newline=""))
    try:
        header = next(reader, None)
    except csv.Error as error:
        raise ImportFileError(f"The file couldn't be read as CSV ({error}).") from error

    def records():
        try:
            for values in reader:
                yield reader.line_num, values
        except csv.Error as error:
            raise ImportFileError(f"The file couldn't be read as CSV ({error}).") from error

    return header, records()


def _xlsx_records(raw: bytes, *, max_columns: int | None = None, max_unzipped: int | None = None):
    max_columns = max_columns or MAX_COLUMNS
    max_unzipped = max_unzipped or MAX_UNZIPPED_BYTES
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(item.file_size for item in archive.infolist()) > max_unzipped:
                raise ImportFileError(
                    "The file is too big once opened. Split it into smaller files."
                )
        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
    except ImportFileError:
        raise
    except (zipfile.BadZipFile, InvalidFileException, KeyError, OSError, ValueError) as error:
        raise ImportFileError("That doesn't look like an Excel (.xlsx) file.") from error
    sheet = book.worksheets[0]
    rows = sheet.iter_rows(values_only=True, max_col=max_columns)
    first = next(rows, None)
    header = [_cell(v) for v in first] if first else None
    # Excel often keeps formatting in empty columns after the table: ignore those.
    while header and header[-1] == "":
        header.pop()

    def records():
        try:
            for number, values in enumerate(rows, start=2):
                cells = [_cell(v) for v in values]
                # Empty cells after the table are just Excel formatting: drop them.
                while len(cells) > len(header) and cells[-1] == "":
                    cells.pop()
                yield number, cells
        finally:
            book.close()

    return header, records()


def _cell(value) -> str:
    """An Excel cell as the text a CSV would have had."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        # 6.5 -> "6.5", 12.0 -> "12", 0.30000000000000004 -> "0.3".
        try:
            return format(Decimal(repr(value)).quantize(Decimal("1e-10")).normalize(), "f")
        except ArithmeticError:  # absurdly big: let the column's own check refuse it
            return repr(value)
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == time(0) else value.isoformat()
    if isinstance(value, (date, time)):
        return value.isoformat()
    return str(value).strip()


def _check(header, records, *, required, columns, noun) -> list[dict]:
    if not header or not any(header):
        raise ImportFileError("The file is empty.")
    headers = [(h or "").strip().lower() for h in header]
    missing = [c for c in required if c not in headers]
    if missing:
        raise ImportFileError(f"Missing column(s): {', '.join(missing)}. Download the template.")
    unknown = [h for h in headers if h and h not in columns]
    if unknown:
        raise ImportFileError(f"Unknown column(s): {', '.join(unknown)}.")
    if len(set(headers)) != len(headers):
        raise ImportFileError("A column appears twice.")
    rows = []
    for number, values in records:
        if len(values) > len(headers):
            raise ImportFileError(f"Row {number} has more cells than there are columns.")
        if len(rows) >= MAX_ROWS and any(values):
            raise ImportFileError(f"Too many rows (max {MAX_ROWS}). Split the file.")
        cells = {h: (v or "").strip() for h, v in zip(headers, values, strict=False)}
        for h in headers[len(values) :]:
            cells[h] = ""
        if any(cells.values()):  # skip fully blank lines
            cells["_row"] = number
            rows.append(cells)
    if not rows:
        raise ImportFileError(f"The file has a header but no {noun}.")
    return rows


def template_xlsx(columns: list[str], example: dict, *, sheet: str) -> bytes:
    """The import template as an Excel file: bold header, one example row, and every column
    stored as text so Excel keeps codes like 00123 as typed."""
    book = Workbook()
    ws = book.active
    ws.title = sheet
    ws.append(columns)
    ws.append([example.get(c, "") for c in columns])
    for i, column in enumerate(columns, start=1):
        ws.cell(row=1, column=i).font = Font(bold=True)
        letter = ws.cell(row=1, column=i).column_letter
        longest = max(len(column), len(str(example.get(column, ""))))
        ws.column_dimensions[letter].width = max(12, longest + 4)
        for row in range(2, 1002):
            ws.cell(row=row, column=i).number_format = "@"
    ws.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def template_response(importer, name: str, file_format: str):
    """The import template as a download: Excel unless ?type=csv is asked for."""
    from django.http import HttpResponse

    if file_format == "csv":
        response = HttpResponse(importer.template_csv(), content_type="text/csv; charset=utf-8")
        filename = f"{name}.csv"
    else:
        response = HttpResponse(importer.template_xlsx(), content_type=XLSX_CONTENT_TYPE)
        filename = f"{name}.xlsx"
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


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
