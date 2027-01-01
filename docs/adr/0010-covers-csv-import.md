# ADR-0010: Cover images and CSV import

- Status: Accepted
- Date: 2027-01-01

## Context

The library needs cover images and a bulk import path. Covers must be served without external runtime resources, and CSV imports should accept the common German and English spreadsheet layouts users produce.

## Decision

### Covers

- Store uploaded covers as files under `<MYBIB_DATA_DIR>/covers/<item_id>-<uuid>.<ext>`; the item table stores only `cover_filename` (migration `0002_item_cover`).
- Endpoints (all authenticated): `POST /api/items/{id}/cover` (multipart `file`, max 5 MB, magic-byte validation for JPEG/PNG/WebP/GIF), `GET /api/items/{id}/cover` (served through FastAPI, `Cache-Control: private, max-age=3600`), `DELETE /api/items/{id}/cover`.
- Replacing or removing a cover (and deleting an item) removes the old file from disk. `ItemRead.cover_url` returns `/api/items/{id}/cover` or `null`.
- The UI shows thumbnails in the list and a large cover with upload/replace/remove controls on the detail page; placeholder icon when no cover exists. Cache-busting uses `?v=<updated_at>`.
- No external image URLs are loaded at runtime; covers are local files only.

### CSV import

- `POST /api/items/import/csv` (authenticated, multipart `file`, max 5 MB, UTF-8 with optional BOM) imports items and returns `{ imported, failed, errors: [{ row, message }] }`; invalid rows are reported with their line number while valid rows are imported.
- Delimiter is detected from the header line (semicolon, comma, or tab). Header names and values are mapped from both German and English labels (e.g. `titel`/`title`, `medienart`/`media_type`, `zustand`/`condition`, `kaufpreis`/`purchase_price`, `kaufdatum`/`purchase_date`); dates accept `YYYY-MM-DD` and `DD.MM.YYYY`, prices accept comma or dot decimals.
- Rows are validated through the same `ItemCreate` Pydantic schema as the API; required column is title/titel.
- The UI offers a CSV import panel (hides the list while open), result/error list, and a locally generated template CSV download.
- Tests cover cover upload/replace/delete and CSV parsing (German/English headers, semicolon/comma, row errors, auth).

## Consequences

- Cover files live in the data volume and are included in `setup.sh backup` archives; orphaned files are avoided by deleting old covers on replace/delete.
- CSV import is synchronous (single household); very large files are rejected at 5 MB.
- Adding more import formats later can reuse the `parse_csv_import` module.
