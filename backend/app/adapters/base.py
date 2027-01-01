from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from time import monotonic
from urllib.parse import urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from protego import Protego

USER_AGENT = "mybib/0.1 (+https://github.com/reko114/mybib)"
DAY = 86400


class AdapterError(Exception):
    def __init__(self, message: str, pause_seconds: int = 3600):
        super().__init__(message)
        self.pause_seconds = pause_seconds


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
_LABEL = re.compile(r"\b(?:Ankaufspreis|Du erhältst|Wir zahlen dir)\s*:?\s*$", re.IGNORECASE)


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


async def fetch(client: httpx.AsyncClient, url: str, limit: int) -> str:
    async with client.stream(
        "GET",
        url,
        headers={"User-Agent": USER_AGENT, "Accept-Language": "de"},
        follow_redirects=False,
    ) as response:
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
    selectors: str
    _rules: Protego | None = None
    _expires = 0.0

    def search_url(self, query: str) -> str:
        raise NotImplementedError

    async def search(self, query: str, client: httpx.AsyncClient) -> list[PriceOffer]:
        url = self.search_url(query)
        if self._rules is None or monotonic() >= self._expires:
            text = await fetch(client, self.origin + "/robots.txt", 512_000)
            if "<html" in text.lower() or not re.search(r"(?im)^\s*user-agent\s*:", text):
                raise AdapterError("Cannot verify robots.txt", DAY)
            self._rules = Protego.parse(text)
            self._expires = monotonic() + DAY / 2
        rules = self._rules
        if not rules.can_fetch(url, "mybib"):
            raise AdapterError("Search disallowed by robots.txt", DAY)
        if rules.request_rate("mybib") or rules.crawl_delay("mybib"):
            raise AdapterError("Custom robots.txt rate policy; automatic access paused", DAY)
        html = await fetch(client, url, 2_000_000)
        if "cf-chl" in html or "Just a moment..." in html:
            raise AdapterError("Browser verification required", DAY)
        return await asyncio.to_thread(self.parse, html, query)

    def parse(self, html: str, query: str = "") -> list[PriceOffer]:
        soup = BeautifulSoup(html, "html.parser")
        offers: dict[str, PriceOffer] = {}
        for link in soup.select(self.selectors):
            url = urljoin(self.origin, link["href"])
            if not url.startswith(self.origin + "/"):
                continue
            card = link.find_parent(["article", "li"]) or link
            text = card.get_text(" ", strip=True)
            match = _PRICE_RE.search(text)
            price = extract_price(text)
            if not price or not match or not _LABEL.search(text[: match.start()]):
                continue
            if len(card.select(self.selectors)) > 1:
                continue
            image = link.find("img")
            title = (image.get("alt", "") if image else "") or link.get_text(" ", strip=True)
            # Avoid attributing recommendations or another edition to this item.
            if query:
                fields = [text, urlsplit(url).path, str(card.get("data-ean", ""))]
                pattern = rf"(?<!\w){re.escape(query)}(?!\w)"
                if not any(re.search(pattern, field, re.IGNORECASE) for field in fields):
                    continue
            if title.strip():
                offers[url] = PriceOffer(title=title[:300], price=price, url=url)
            if len(offers) == 5:
                break
        return list(offers.values())
