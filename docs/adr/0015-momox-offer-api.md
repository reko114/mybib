# ADR-0015: momox offer API

- Status: Accepted
- Date: 2027-01-01
- Supersedes: the link-only momox decision in ADR-0014; for momox only, the robots.txt and "no internal API calls" rules in ADR-0012

## Context

ADR-0014 made momox link-only because `www.momox.at` answers plain requests with a Cloudflare challenge. A [Stack Overflow answer](https://stackoverflow.com/a/67750421) (Andrej Kesely, CC BY-SA 4.0) pointed to a separate host, `api.momox.de`. On 2027-01-01 plain requests with a mybib User-Agent and no cookies returned JSON there without a challenge, including Austrian offers (`X-MARKETPLACE-ID: momox_at`).

The endpoint is undocumented and needs the constant token that momox's web app ships to every visitor. `https://api.momox.de/robots.txt` returned HTTP 403 to our fetch, and the current terms could not be reviewed. momox has not approved this use.

## Decision

- Query `GET https://api.momox.de/api/v4/media/offer/?ean=<EAN>` with the public token and mybib's own User-Agent. Send no cookies or personal credentials.
- Accept this as an explicit exception, made by the project owner, to the robots.txt rule. State in the README and the settings that the tool is for testing only and used at the user's own risk.
- Map responses strictly: `offer` needs a matching EAN, currency `eur` and a positive price; `no_offer` with a matching EAN means "not bought"; `product_error` is an unknown product. Anything else is an error, never a price.
- Check one scheduled item every 5 minutes, with a random offset of up to one minute either way, instead of ADR-0012's 20. The offset avoids a fixed rhythm; it does not disguise mybib, which keeps its own User-Agent. Neither value comes from a provider; 20 minutes was a cautious guess. 50 items now take about 4 h 10 min per pass. From 50 automatically checked items on, the library and settings show a warning (`price_check_items` in `GET /api/settings`); checks continue.
- Keep ADR-0012's other limits: `forsale` items only, and a pause of at least one day on HTTP 401, 403 or 429. HTTP 404 also pauses for a day because it means the endpoint is gone. Never bypass a challenge.
- Keep the bookmarklet and manual entry as fallback. The bookmarklet now also accepts hyphenated offer addresses.
- Remove the link-only adapter mode and the `manual` check status, which no adapter uses any more.

## Consequences

- momox needs no manual step per item. Existing installations with momox enabled start querying it after the update; it can be disabled in the settings.
- The token, path or client version may stop working at any time. If momox objects or blocks access, disable the adapter and return to ADR-0014.
- A failed automatic attempt counts for the check interval, so the item leaves the `/momox` list until the next one. Its price can still be entered on the detail page.
