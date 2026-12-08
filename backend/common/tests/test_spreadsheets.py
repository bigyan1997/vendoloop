"""Reading uploaded spreadsheets: Excel files become the same rows a CSV would, and the same
safety rules apply."""

import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from openpyxl import Workbook

from common import csv_files
from common.csv_files import ImportFileError, read_rows

COLUMNS = ["sku", "name", "price", "qty"]


def xlsx(rows, *, extra_sheet=None) -> bytes:
    """A real .xlsx file made in memory."""
    book = Workbook()
    for row in rows:
        book.active.append(row)
    if extra_sheet:
        other = book.create_sheet("Other")
        for row in extra_sheet:
            other.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def read(content: bytes, name="file.xlsx"):
    return read_rows(
        SimpleUploadedFile(name, content), required=["sku"], columns=COLUMNS, noun="rows"
    )


def test_cells_become_the_text_a_csv_would_have():
    rows = read(xlsx([["SKU", "Name", "Price", "Qty"], ["00123", " Café latte ", 6.5, 12.0]]))
    assert rows == [{"sku": "00123", "name": "Café latte", "price": "6.5", "qty": "12", "_row": 2}]


def test_float_noise_is_tidied():
    rows = read(xlsx([["sku", "price"], ["A", 0.1 + 0.2]]))
    assert rows[0]["price"] == "0.3"


def test_blank_rows_and_empty_trailing_columns_are_ignored():
    rows = read(xlsx([["sku", "name", None, None], ["A", "x", None, None], [None], ["B", "y"]]))
    assert [(r["sku"], r["_row"]) for r in rows] == [("A", 2), ("B", 4)]


def test_formulas_are_never_run_only_saved_values_are_read():
    # A file saved by a program that didn't calculate it has no saved value: it's blank.
    rows = read(xlsx([["sku", "name"], ["A", "=1+1"]]))
    assert rows[0]["name"] == ""


def test_only_the_first_sheet_is_read():
    rows = read(xlsx([["sku"], ["A"]], extra_sheet=[["sku"], ["B"]]))
    assert [r["sku"] for r in rows] == ["A"]


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([["sku", "name"], ["A", "x", "extra"]], "more cells than there are columns"),
        ([["name"], ["x"]], "Missing column(s): sku"),
        ([["sku", "secret"], ["A", "x"]], "Unknown column(s): secret"),
        ([["sku"]], "no rows"),
        ([], "The file is empty"),
    ],
)
def test_same_rules_as_csv(rows, message):
    with pytest.raises(ImportFileError, match=message.replace("(", r"\(").replace(")", r"\)")):
        read(xlsx(rows))


def test_a_file_that_isnt_excel_is_refused():
    with pytest.raises(ImportFileError, match="doesn't look like an Excel"):
        read(b"not a zip at all")


def test_a_zip_bomb_is_refused_before_opening(monkeypatch):
    monkeypatch.setattr(csv_files, "MAX_UNZIPPED_BYTES", 10_000)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/huge.xml", "0" * 1_000_000)  # tiny compressed, huge opened
    with pytest.raises(ImportFileError, match="too big once opened"):
        read(out.getvalue())


def test_too_many_rows():
    rows = [["sku"]] + [[f"S{i}"] for i in range(csv_files.MAX_ROWS + 1)]
    with pytest.raises(ImportFileError, match="Too many rows"):
        read(xlsx(rows))


def test_template_keeps_codes_as_text():
    from openpyxl import load_workbook

    book = load_workbook(io.BytesIO(csv_files.template_xlsx(COLUMNS, {"sku": "00123"}, sheet="T")))
    sheet = book.active
    assert [c.value for c in sheet[1]] == COLUMNS
    assert sheet["A2"].value == "00123" and sheet["A3"].number_format == "@"
