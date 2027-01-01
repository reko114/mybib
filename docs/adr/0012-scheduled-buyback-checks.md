# ADR-0012: Scheduled buyback checks

- Status: Accepted; the 20-minute pass interval is superseded by ADR-0015
- Date: 2027-01-01

## Context

A household may have about 50 items for sale and want updated buyback offers every few days. The old rebuy lookup used the retail shop. A retail price, a recommendation or an unrelated amount on the page can mislead the seller. Automated access is also restricted: on review, rebuy's [robots.txt](https://www.rebuy.de/robots.txt) disallowed `/verkaufen/suche` and `q=` queries. [momox.at](https://www.momox.at/robots.txt) returned a browser challenge. No authorized public buyback API for these two markets was verified.

## Decision

- Run one cancellable FastAPI lifespan task in the existing single Uvicorn process. Wait 20 minutes before the first pass and between passes. Select at most one item per pass, never run catch-up bursts. Prefer unchecked items, then the oldest due attempt, with item ID as tie breaker. With continuous uptime and both platforms responding, 50 items take about 16 h 40 min for the initial pass. Multiple workers or replicas would need distributed coordination.
- Automatically check only `forsale` items with an ISBN/EAN/UPC-shaped identifier (8, 10, 12 or 13 characters after removing spaces and hyphens; no checksum validation). Manual checks keep the title/creator fallback. Read `enabled_platforms` and `price_check_interval_days` each pass. An empty platform list stops outbound checks. Keep ADR-0005's 1–30 day range and supersede its default with three days to reduce requests. Explicitly saved intervals are retained.
- Migration `0004_price_attempts` stores one timestamp per item and platform, seeded from previous snapshots. Count manual, empty and failed attempts. A paused platform does not consume an attempt. Only offers create snapshots. Existing historical prices may include retail prices; their origin cannot be determined reliably and they are retained.
- Serialize manual and scheduled checks. Manual POST can return HTTP 429 while busy or 409 if the item changed in flight. Preserve the existing response schema; platform pauses and access failures use `status=error`. Persist a per-platform cooldown in `settings`: one minute after success or no results, one hour on ordinary errors, at least one day for HTTP 401/403/429, policy refusals and browser challenges. Honor longer `Retry-After` values. Never hold a database transaction open during HTTP requests.
- Identify mybib, use Protego (BSD-3-Clause) for wildcard-aware robots rules, cache rules for 12 hours and fail closed on inaccessible policy, unsupported rate directives and redirects. Limit response size and overall time. Accept only explicitly labeled positive buyback prices in matching product cards. Respect provider terms independently of robots rules. No browser automation, internal API calls or bypasses.

- Expose active cooldowns in `GET /api/settings` as `price_paused_until` (UTC). Let the admin transcribe a positive EUR quote with `POST /api/items/{id}/prices` without initiating a request or resetting the schedule. Migration `0005_price_source` distinguishes `manual` and `provider` observations. Keep previous rows as `legacy` in history and exclude them from the latest offers because earlier adapters could return retail prices.

## Consequences

Both providers may remain unavailable. The HTML selectors and search routes are provisional; parser tests use synthetic fixtures. Reliable live prices require authorized access and verification against real buyback responses. A blocked provider is retried at most once per day for the entire library. The adapter can be disabled independently. Logs record platform errors; scheduled failures do not add fake zero prices to history.
