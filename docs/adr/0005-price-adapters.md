# ADR-0005: Price-check adapter architecture and initial platforms

- Status: Accepted
- Date: 2027-01-01

## Context

mybib should check resale prices for media items on external platforms. Platforms differ in data, access methods, and terms. The first supported platforms are **rebuy.de** and **momox.at**.

## Decision

1. **Initial platforms:** rebuy.de and momox.at. Each platform is implemented as its own adapter behind a common interface.
2. **Interface:** adapters support lookup by ISBN/EAN/UPC or title and return normalized price data: platform, price, currency, condition, availability, URL, timestamp.
3. **Access method:** prefer official APIs where available; otherwise use scraping within platform terms of service, `robots.txt`, and conservative rate limits. Do not bypass access controls, CAPTCHAs, or other protections.
4. **Storage & jobs:** price checks run as background jobs (manual and scheduled) and store immutable `PriceSnapshot` records; the UI shows the latest prices and history.
5. **Fail soft:** a failing or blocked platform must not affect other adapters or the rest of the app; errors are logged and visible in the UI.
6. **Non-goal:** no automatic buying/selling; price checks are informational only.
7. **Check interval:** expressed in days, minimum 1, default 1, maximum 30 (`price_check_interval_days`; legacy minute-based setting is converted on read).

## Consequences

- Scraping adapters are fragile and may need maintenance when platform sites change.
- Platform configuration (enabled/disabled, check intervals) is stored in settings; no secrets in code.
- A ToS/legal review is required before adding further platforms; each new platform adds one adapter module and tests.
- Adapters can be disabled if a platform changes its terms or blocks automated access.
