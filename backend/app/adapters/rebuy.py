import re

from bs4 import BeautifulSoup

from .base import (
    DAY,
    ITEM_PAUSE,
    AdapterError,
    PriceAdapter,
    PriceOffer,
    extract_price,
    normalize_ean,
)

_CHALLENGE = re.compile(r"Gleich geht.s weiter|kein Roboter|Just a moment|cf-chl", re.IGNORECASE)


class RebuyAdapter(PriceAdapter):
    """Reads the server-rendered selling page the user linked to the item."""

    name = "rebuy"
    label = "rebuy.de"
    origin = "https://www.rebuy.de"
    link_field = "rebuy_url"

    def parse(self, html: str, ean: str, url: str) -> list[PriceOffer]:
        soup = BeautifulSoup(html, "html.parser")
        codes = soup.select_one('[data-cy="ean-isbn-identifiers"]')
        heading = soup.select_one('[data-cy="product-information"] h1')
        box = soup.select_one('[data-cy="price-box"]')
        if not codes or not heading or not box:
            if _CHALLENGE.search(html):
                raise AdapterError("Browser verification required", DAY)
            raise AdapterError("Unexpected page layout", ITEM_PAUSE)
        # rebuy splits codes across elements: "0045496479<span>770</span>".
        found = {normalize_ean(code) for code in re.findall(r"\d{7,}[\dX]", codes.get_text())}
        if ean not in found:
            raise AdapterError("EAN mismatch", ITEM_PAUSE)
        amount = box.select_one('[data-cy="product-price"]')
        if amount is None:
            button = box.select_one('[data-cy="add-to-cart-button"]')
            if button is not None and button.has_attr("disabled"):
                return []
            raise AdapterError("Price not found", ITEM_PAUSE)
        price = extract_price(amount.get_text(" ", strip=True))
        if not price or "Unser Angebot" not in box.get_text(" ", strip=True):
            raise AdapterError("Price not found", ITEM_PAUSE)
        for suffix in heading.select("span"):
            suffix.decompose()
        return [PriceOffer(title=heading.get_text(" ", strip=True)[:300], price=price, url=url)]
