# ADR-0009: ISBN camera scanning and automatic metadata lookup

- Status: Accepted
- Date: 2027-01-01

## Context

Adding media one by one is tedious. Users want to scan the ISBN/EAN barcode with a phone or laptop camera and have title, author, publisher, year and media type filled in automatically where possible. The feature must work without external runtime assets and degrade gracefully when a barcode cannot be found or the camera is unavailable.

## Decision

- **Camera scanning** happens entirely in the browser using `@zxing/browser` + `@zxing/library` (EAN-13/EAN-8/UPC-A/UPC-E formats). The ZXing code is loaded via dynamic import only when the user starts the scanner, so it is not part of the initial bundle. No remote scripts or services are used. Camera access requires a secure context (HTTPS or localhost); users can always enter the ISBN/EAN manually.
- **Metadata lookup** is ISBN-based and proxied by the backend (`GET /api/metadata/isbn/{isbn}`, authenticated) to avoid browser CORS issues and keep a single User-Agent: try Open Library, DNB (Deutsche Nationalbibliothek SRU/OAI-DC, good German book coverage), Google Books, then MusicBrainz, each failing soft (per-request timeout capped at 8 s). ISBN-10 is validated and converted to ISBN-13; ISBN-13/EAN-13 checksums are validated (invalid input returns 400). Found metadata fills the add-item form (title, creator, publisher, year, media type, normalized identifier); "not found" (404) leaves the form editable for manual input.
- **New media type** `map` ("Karte" / "Map") for country/hiking maps.
- **New status** `forsale` ("Zu verkaufen" / "For sale").
- **Price-check interval** is specified in days: API validation `1 <= days <= 30` (default 1), UI input in days.

## Consequences

- Camera scanning only works over HTTPS (reverse proxy) or localhost, and only after granting camera permission.
- Metadata quality and coverage depend on the external sources; non-book media may not be found (manual entry remains).
- Lookup requests are user-triggered or scan-triggered; the backend contacts the metadata providers only on demand.
- Adding a new metadata source is a small backend function; the endpoint contract stays stable.
