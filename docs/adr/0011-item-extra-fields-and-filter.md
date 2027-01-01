# ADR-0011: Origin, owner, sale fields, manga/disposed and default archive filter

- Status: Accepted
- Date: 2027-01-01

## Context

The library needs provenance and ownership tracking, sale details for sold items, two additional classifications (manga, disposed) and a cleaner default list view. German UI labels should use gender-inclusive forms (e.g. Autor:in, Eigentümer:in, Käufer:in).

## Decision

- **Origin (`source`) and owner (`owner`):** free-text fields on items (max 200 chars). The form offers suggestions from existing distinct non-empty values via `GET /api/items/suggestions` returning `{source: [...], owner: [...]}` and native `<datalist>` inputs (e.g. "Rebuy", "Carina"). No separate lookup table is needed.
- **Sale fields (`sale_price`, `sale_date`, `buyer`, `invoice_number`):** stored on items; shown in the add/edit form only while status is `sold` ("Verkauft") and displayed on the detail page when status is sold or any sale field is set. CSV import supports the matching German/English columns.
- **Media type `manga`** ("Manga") and **status `disposed`** ("Entsorgt") added to API schema, frontend selects/filters, badges, CSV mapping and i18n.
- **Default archive filter:** the item list hides items with status `sold` or `disposed` by default. `GET /api/items` excludes them unless `include_archived=true` or an explicit `status` filter is passed; filtering by `sold` or `disposed` bypasses the default filter automatically. The UI has a "Verkaufte und entsorgte Medien anzeigen" checkbox (checked/disabled when filtering those statuses).
- **Back to library link:** the add-item and CSV-import panels show a "Zur Mediathek wechseln" button that returns to the list view.
- **German gendering:** labels use colon forms (Autor:in / Interpret:in, Eigentümer:in, Käufer:in).
- Schema migration `0003_item_extra_fields` adds the six new columns with server defaults for existing rows.

## Consequences

- Suggestions endpoint runs two simple `DISTINCT` queries on SQLite; fine for household scale.
- Sale fields remain stored if status changes away from sold (hidden, not deleted); data is preserved.
- Existing items default to empty origin/owner and no sale fields via migration defaults.
- CSV import and form payloads include the new fields; CSV template download documents the columns.
