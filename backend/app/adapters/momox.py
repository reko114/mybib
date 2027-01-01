from __future__ import annotations

from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from .base import PriceAdapter, PriceOffer, extract_price

BASE_URL = "https://www.momox.at"


class MomoxAdapter(PriceAdapter):
    name = "momox"
    label = "momox.at"

    def search_url(self, query: str) -> str:
        return f"{BASE_URL}/suchen?search={quote_plus(query)}"

    def parse(self, html: str) -> list[PriceOffer]:
        soup = BeautifulSoup(html, "html.parser")
        offers: list[PriceOffer] = []
        seen: set[str] = set()

        selectors = 'a[href*="/artikel/"], a[href*="/produkt/"], a[href*="/shop/"]'
        for link in soup.select(selectors):
            href = link.get("href") or ""
            if not href or href in seen:
                continue

            card = link
            card_text = ""
            for _ in range(4):
                card_text = card.get_text(" ", strip=True)
                if extract_price(card_text):
                    break
                if card.parent is None:
                    break
                card = card.parent
            price = extract_price(card_text)
            if price is None:
                continue

            title = ""
            img = link.find("img")
            if img is not None:
                title = (img.get("alt") or "").strip()
            if not title:
                title = link.get_text(" ", strip=True)
            if not title:
                continue

            url = urljoin(BASE_URL, href)
            seen.add(href)
            offers.append(
                PriceOffer(
                    title=title[:300],
                    price=price,
                    currency="EUR",
                    condition="gebraucht",
                    url=url,
                    available=True,
                )
            )
            if len(offers) >= 5:
                break
        return offers
