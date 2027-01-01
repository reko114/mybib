from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import monotonic

import httpx
from protego import Protego

USER_AGENT = "mybib/0.1 (+https://github.com/reko114/mybib)"
DAY = 86400
ITEM_PAUSE = 60  # The problem concerns one item, not the whole platform.


class AdapterError(Exception):
    def __init__(self, message: str, pause_seconds: int = 3600):
        super().__init__(message)
        self.pause_seconds = pause_seconds


class PageNotFound(AdapterError):
    pass


@dataclass
class PriceOffer:
    title: str
    price: float
    currency: str = "EUR"
    condition: str = ""
    url: str = ""
    available: bool = True


_AMOUNT = r"[0-9]{1,4}(?:[.,][0-9]{2})?"
_PRICE_RE = re.compile(
    rf"(?<![\d.,-])({_AMOUNT})\s*(?:€|EUR)|(?:€|EUR)\s*({_AMOUNT})(?![\d.,])", re.IGNORECASE
)


def normalize_ean(value: str) -> str:
    """Return a comparable EAN: ISBN-10 and UPC-A become 13 digits, invalid input ''."""
    code = re.sub(r"[\s-]", "", value).upper()
    if re.fullmatch(r"[0-9]{9}[0-9X]", code):
        base = "978" + code[:9]
        total = sum(int(digit) * (3 if i % 2 else 1) for i, digit in enumerate(base))
        return base + str(-total % 10)
    if re.fullmatch(r"[0-9]{12}", code):
        return "0" + code
    return code if re.fullmatch(r"[0-9]{8}|[0-9]{13}", code) else ""


def extract_price(text: str) -> float | None:
    matches = list(_PRICE_RE.finditer(text))
    if len(matches) != 1:
        return None
    match = matches[0]
    return float((match[1] or match[2]).replace(",", "."))


def retry_after(value: str) -> int:
    try:
        return int(value)
    except ValueError:
        try:
            return int((parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()) + 1
        except (TypeError, ValueError, OverflowError):
            return 0


async def fetch(
    client: httpx.AsyncClient, url: str, limit: int, headers: dict[str, str] | None = None
) -> str:
    async with client.stream(
        "GET",
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "de", **(headers or {})},
        follow_redirects=False,
    ) as response:
        if response.status_code in (404, 410):
            raise PageNotFound("Product page not found", ITEM_PAUSE)
        if response.status_code != 200:
            pause = DAY if response.status_code in (401, 403, 429) else 3600
            raise AdapterError(
                f"HTTP {response.status_code} from {response.url.host}",
                max(pause, retry_after(response.headers.get("Retry-After", ""))),
            )
        body = bytearray()
        async for chunk in response.aiter_bytes(65536):
            if len(body) + len(chunk) > limit:
                raise AdapterError("Response too large")
            body.extend(chunk)
        return body.decode(response.encoding or "utf-8", errors="replace")


class PriceAdapter:
    name: str
    label: str
    origin: str
    # Item attribute holding the product page URL supplied by the user.
    link_field = ""
    _rules: Protego | None = None
    _expires = 0.0

    async def search(
        self, identifier: str, url: str, client: httpx.AsyncClient
    ) -> list[PriceOffer]:
        """Read one product page. An empty list means: currently not bought."""
        ean = normalize_ean(identifier)
        if not ean:
            raise AdapterError("No valid ISBN/EAN/UPC to verify the product", ITEM_PAUSE)
        if self._rules is None or monotonic() >= self._expires:
            text = await fetch(client, self.origin + "/robots.txt", 512_000)
            if "<html" in text.lower() or not re.search(r"(?im)^\s*user-agent\s*:", text):
                raise AdapterError("Cannot verify robots.txt", DAY)
            self._rules = Protego.parse(text)
            self._expires = monotonic() + DAY / 2
        rules = self._rules
        if not rules.can_fetch(url, "mybib"):
            raise AdapterError("Page disallowed by robots.txt", DAY)
        if rules.request_rate("mybib") or rules.crawl_delay("mybib"):
            raise AdapterError("Custom robots.txt rate policy; automatic access paused", DAY)
        html = await fetch(client, url, 2_000_000)
        return await asyncio.to_thread(self.parse, html, ean, url)

    def parse(self, html: str, ean: str, url: str) -> list[PriceOffer]:
        raise NotImplementedError
