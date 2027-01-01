# ADR-0014: Linked rebuy pages instead of searches

- Status: Accepted; the momox decision is superseded by ADR-0015
- Date: 2027-01-01
- Supersedes: the search-based lookup in ADR-0005 and ADR-0012

## Context

Both search-based adapters always failed. rebuy's `robots.txt` disallows `/verkaufen/suche`; momox's search URL was guessed. Live tests on 2027-01-01 from a residential connection showed:

- rebuy product pages (`/verkaufen/<category>/<title>_<id>`) are not disallowed. They are server-rendered and contain title, EAN and offer, so a plain HTTP request with mybib's own User-Agent is enough. The URL cannot be derived from an EAN.
- momox.at answers every plain request, including `robots.txt`, with HTTP 403 and a Cloudflare challenge. Unmodified headless Chromium was still challenged after 35 seconds on `/offer/<EAN>`.

## Decision

- **rebuy:** store the product page once per item (`items.rebuy_url`, migration `0006_item_rebuy_url`). The user finds it by opening the rebuy search. The server requests only that page. Validation restricts it to `https://www.rebuy.de/verkaufen/...` and drops the query, which also prevents requests to arbitrary hosts.
- Accept a price only if the page lists the item's EAN (ISBN-10 and UPC-A are converted) and the price box is labelled "Unser Angebot". No price together with a disabled sell button means "currently not bought" (`no_results`). Anything else is an error, never a zero price.
- EAN mismatch, a missing page or an unreadable layout pause the platform for one minute only, since they concern one item. ADR-0012's longer pauses still apply to access failures.
- **momox:** link-only (`automatic = False`, result status `manual`). The UI links to `https://www.momox.at/offer/<EAN>` and the user records the price manually. No challenge bypass. `/momox` lists items whose price is due (`GET /api/items/prices/due`). A bookmarklet run by the user on the open offer passes EAN, price and title to mybib in the URL fragment; it sends no request to momox. Fragments are untrusted, so mybib validates them and saves only after confirmation. If more than one offer is found around the title, the price stays empty. "Not bought" records an attempt (`POST /api/items/{id}/prices/not-bought`) and keeps the last price.
- Items without a rebuy link return `no_link` and are skipped by the scheduler. Neither status sends a request, records an attempt or pauses a platform.
- No browser automation: it is not needed for rebuy and does not help with momox. This keeps the image small enough for a Raspberry Pi.

## Alternatives

[reverse-api-engineer](https://github.com/kalil0321/reverse-api-engineer) generates clients for a site's internal endpoints. rebuy's `robots.txt` disallows `*/api`, its product pages already contain the data, and a generated momox client would face the same challenge. Not used.

## Consequences

- Each item needs one manual step before automatic checks work. CSV import accepts `rebuy_url` or `rebuy_link`.
- Selectors rely on rebuy's `data-cy` attributes and may need maintenance. Electronics are unsupported because rebuy asks for their condition first.
- Access from a data center address may behave differently.
