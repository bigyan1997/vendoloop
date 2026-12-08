# `common`: shared helpers

## What it's for

Small building blocks every other app uses, so rules like rounding, GST and "what day is it
in Sydney" are written once. It doesn't depend on any other Vendoloop app.

## Money: `common/money.py`

Money is always `Decimal`. Prices are stored **ex GST**.

| Function | What it does | Example |
|---|---|---|
| `to_money(value)` | Rounds to cents, 0.005 goes up. Refuses floats. | `to_money("1.005")` → `1.01` |
| `gst_amount(amount, gst_applicable=True)` | GST on one line (10%), or 0.00 if GST-free | `gst_amount(Decimal("10"))` → `1.00` |
| `add_gst(amount, gst_applicable=True)` | Line total including GST | `add_gst(Decimal("10"))` → `11.00` |

**Rule:** GST is rounded per line, then lines are added up for the invoice.

## Sydney time: `common/time.py`

The database stores UTC. Anything a person would call a date or a time (cutoffs, delivery
days, "today") uses Sydney time. **Never call `date.today()` or `datetime.now()` directly.**

| Function | What it does |
|---|---|
| `sydney_now()` | Current time in Sydney |
| `sydney_today()` | Today's date in Sydney (from 10 or 11 am UTC it's already tomorrow) |
| `to_sydney(dt)` | Converts a timezone-aware datetime to Sydney time |
| `sydney_datetime(day, at)` | A Sydney wall-clock time on a date, e.g. a 2 pm cutoff |

Daylight saving is handled by Python's `zoneinfo`. It ends on the first Sunday in April
(3 am → 2 am) and starts on the first Sunday in October (2 am → 3 am). On the October day,
2:00 to 3:00 am doesn't exist, so **don't schedule jobs in that hour**.

## Domain errors: `common/errors.py`

Services raise these when a business rule is broken. A single DRF exception handler
(`api_exception_handler`, set in settings) turns them into JSON, so views don't need
`try/except` for each rule.

| Error | HTTP | `code` |
|---|---|---|
| `DomainError` (base) | 400 | `domain_error` |
| `PlanLimitReached` | 403 | `plan_limit_reached` |
| `FeatureNotAvailable` | 403 | `feature_not_available` |

Response shape:

```json
{ "detail": "You've reached the limit on your plan. Upgrade to add more.", "code": "plan_limit_reached" }
```

DRF's own errors get a `code` too, whenever there's a single message: `not_authenticated`,
`permission_denied`, `throttled`, `two_factor_setup_required`, `wrong_site`... **The app
should react to `code`, never to the wording of `detail`**, which may change.

Pass a message for a specific case: `raise DomainError("Cutoff for Monday has passed.")`.
New rule errors (e.g. `CutoffPassed`) subclass `DomainError` in the app that owns the rule.

## Australian validators: `common/validators.py`

| Validator | Accepts |
|---|---|
| `validate_abn` | 11 digits passing the ATO checksum, no spaces |
| `validate_postcode` | 4 digits |
| `validate_au_phone` | 8 to 12 digits once spaces, brackets, dashes and a leading `+` are removed |

## Encrypting stored secrets: `common/crypto.py`

`encrypt(text)` / `decrypt(text)` using Fernet (AES + HMAC) with `FIELD_ENCRYPTION_KEY`.
Used for two-factor secrets now, and Xero/OptimoRoute keys later. `FIELD_ENCRYPTION_KEY` can
hold several comma-separated keys (newest first) so keys can be rotated. Development uses a
fixed dev-only key; production refuses to start without a real one.

## Reading spreadsheet uploads (CSV or Excel): `common/csv_files.py`

Every import (products, price lists) reads files through `read_rows(upload, required=...,
columns=..., noun=...)`. It takes **.xlsx or .csv** (old .xls gets "save as .xlsx"), 2 MB and
5,000 rows at most. Both kinds become the same rows, so every check after that is shared:
missing/unknown/repeated columns refused, row numbers as in the spreadsheet.

- **CSV:** no binary content, UTF-8 or older Excel's encoding.
- **Excel** (`openpyxl`, with `defusedxml` blocking XML attacks): the **first sheet** only,
  read as the **values Excel last saved, never formulas**. The file's unzipped size is
  checked before opening (40 MB cap), so a tiny "zip bomb" can't fill the server's memory.
  Numbers become plain text the way a CSV would have them (6.5 → "6.5", 12.0 → "12"); empty
  columns and rows Excel keeps for formatting are ignored.
- `template_response(importer, name, type)` serves an import template: Excel by default
  (bold header, example row, every column stored as text so codes like `00123` survive),
  or CSV with `?type=csv`. `text()` refuses cells
starting with `= + - @` (CSV injection); `decimal()` accepts "$1,234.50". Each importer adds
its own row rules on top.

## Image uploads: `common/images.py`

Every uploaded picture (logos, cover photos, product photos) goes through here. Nothing a
stranger uploads is ever stored as-is.

- `clean_image(upload, max_bytes=, max_side=, max_pixels=)` returns a **new WebP file**:
  - The type comes from opening the file with Pillow, never from its name. Only JPEG, PNG and
    WebP are allowed; SVG is refused because it can carry scripts.
  - The file size and the pixel count are checked **before** decoding, so a "decompression
    bomb" (a tiny file claiming a huge picture) is refused.
  - The picture is turned the right way up, shrunk to `max_side`, and redrawn. Metadata (such
    as a phone's GPS location) is dropped, and anything hidden in the original is gone.
  - It gets a random file name.
  - Anything wrong raises a Django `ValidationError` with a plain message.
- `store_image(instance, field, upload, ...)` saves a clean copy into an `ImageField`. The old
  file is deleted once the database change is committed. `clear_image(instance, field)` removes
  the picture.

**Where files live:** `MEDIA_ROOT` (default `backend/media/`, which is git-ignored; override
with the `MEDIA_ROOT` env var), served under `/api/media/` so they share the `/api` forwarding.
In development Django serves them. **Before going live** they need a persistent home: a
Railway volume mounted at `MEDIA_ROOT`, or Cloudinary via `STORAGES` (TODO(phase3)). Tests
write uploads to a temporary folder (`conftest.py`).

## Rich text: `common/richtext.py`

Text written in the admin's editor (bold, lists, links...) is saved as **JSON**, never HTML.
`clean(value, profile)` checks it and rebuilds it from scratch: only known node types, marks
and attributes survive, anything unknown is refused with a plain message, and every link is
checked (`clean_href`: `https://` websites, `mailto:`, `tel:`, or the wholesaler's own
`/welcome`, `/welcome#apply`, `/login`, `/pages/<slug>`; never `javascript:`, `data:`,
`http://` or `//other-site`). Blank lines at the start and end are dropped. The site draws it
with React (`portal/RichText.jsx`), so even a missed check couldn't turn text into code.

| Profile | Allows | Used by |
|---|---|---|
| `PAGE` | Headings (2–3), paragraphs, lists, quotes, divider lines, photos, buttons; bold, italic, underline, links. 30,000 characters | [pages](pages.md) |
| `simple(name, max_text)` | Paragraphs and lists; bold, italic, underline, links | Product descriptions (2,000), landing "About you" (3,000) |

Helpers: `plain_text(doc)` (the words only, one line per paragraph or list item: for search,
CSV and previews), `doc_from_text(text)` (one paragraph per non-empty line), `empty_doc()`,
`walk(doc)`.

## Security headers: `common/security_headers.py`

Adds Content-Security-Policy, Permissions-Policy, Cross-Origin-Resource-Policy and (on the API)
`Cache-Control: no-store` to every response. See [../security.md](../security.md).

## API endpoints

| Method | URL | Who | Response |
|---|---|---|---|
| GET | `/api/v1/health` | Anyone | `{"status": "ok"}` if the API can reach the database |

## Tests

`backend/common/tests/`: rounding, GST and GST-free lines, Sydney "today" across midnight
UTC, daylight saving offsets on both change days, error responses, and API versioning.

```bash
cd backend && source .venv/bin/activate && pytest common
```
