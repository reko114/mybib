from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0 Safari/537.36 mybib/0.1"
)


class AdapterError(Exception):
    """Raised when a platform cannot be queried (HTTP error, blocked, timeout...)."""


@dataclass
class PriceOffer:
    title: str
    price: float
    currency: str = "EUR"
    condition: str = ""
    url: str = ""
    available: bool = True


_PRICE_RE = re.compile(r"(\d{1,4}(?:[.,]\d{2})?)\s*(?:€|EUR)", re.IGNORECASE)


def extract_price(text: str) -> float | None:
    match = _PRICE_RE.search(text or "")
    if not match:
        return None
    return float(match.group(1).replace(",", "."))


def ensure_ok(response: httpx.Response, platform: str) -> None:
    if response.status_code >= 400:
        raise AdapterError(f"HTTP {response.status_code} from {platform}")


class PriceAdapter:
    name: str = ""
    label: str = ""

    def search_url(self, query: str) -> str:  # pragma: no cover - overridden
        raise NotImplementedError

    def parse(self, html: str) -> list[PriceOffer]:  # pragma: no cover - overridden
        raise NotImplementedError

    async def search(self, query: str, client: httpx.AsyncClient) -> list[PriceOffer]:
        response = await client.get(
            self.search_url(query),
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "de-AT,de;q=0.9,en;q=0.5",
            },
            follow_redirects=True,
        )
        ensure_ok(response, self.name)
        return self.parse(response.text)
