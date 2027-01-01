# ADR-0013: Automatic identifier lookup and form ownership

Status: Accepted. Extends ADR-0009.

## Context

The scanner reads more barcode formats than the ISBN endpoint originally accepted.
Slow provider responses could overwrite edits or apply metadata to another item.

## Decision

- Look up a scanned code immediately. For typed codes, look up on Enter or when
  leaving a changed field. Retain the explicit button for retries. Opening an
  existing item does not send its identifier to a provider.
- Keep the authenticated ISBN route. Validate checksums, convert ISBN-10 to
  ISBN-13, and preserve EAN-8, EAN-13 and UPC-A including leading zeros. Expand
  scanned UPC-E to UPC-A in the browser, where the barcode format is known.
- Use the existing book provider order for 978/979 EAN-13 identifiers. Other
  barcodes only go to MusicBrainz. A complete provider failure returns 503;
  at least one successful lookup with no match across providers returns 404.
- Cancel stale requests. Fill empty fields, respect explicitly chosen media
  types, and clear unchanged suggestions when the identifier changes. Keep the
  provider name separate from the item's acquisition source.

## Consequences

Users can enter data manually even during provider outages. Eight-digit manual
input denotes EAN-8. Non-book coverage is limited to MusicBrainz releases.
Changing the identifier of an existing item preserves its saved fields; clear
fields before lookup to replace them.
