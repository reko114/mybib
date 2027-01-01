import json
import re

import httpx

from .base import (
    DAY,
    ITEM_PAUSE,
    AdapterError,
    PageNotFound,
    PriceAdapter,
    PriceOffer,
    fetch,
    normalize_ean,
)

# Undocumented endpoint used by momox's own web app (ADR-0015). The token is the constant
# the site ships to every visitor, not a personal credential. No cookies are sent.
_API = "https://api.momox.de/api/v4/media/offer/"
_HEADERS = {
    "X-API-TOKEN": "2231443b8fb511c7b6a0eb25a62577320bac69b6",
    "X-CLIENT-VERSION": "r5299-76accf6",
    "X-MARKETPLACE-ID": "momox_at",
}


class MomoxAdapter(PriceAdapter):
    """Looks up the Austrian buyback offer by EAN."""

    name = "momox"
    label = "momox.at"
    origin = "https://www.momox.at"

    async def search(
        self, identifier: str, url: str, client: httpx.AsyncClient
    ) -> list[PriceOffer]:
        ean = normalize_ean(identifier)
        if not ean:
            raise AdapterError("No valid ISBN/EAN/UPC to verify the product", ITEM_PAUSE)
        try:
            body = await fetch(client, f"{_API}?ean={ean}", 100_000, _HEADERS)
        except PageNotFound as exc:
            raise AdapterError("momox API not found", DAY) from exc
        return self.parse(body, ean, f"{self.origin}/offer/{ean}")

    def parse(self, html: str, ean: str, url: str) -> list[PriceOffer]:
        try:
            data = json.loads(html)
        except ValueError as exc:
            raise AdapterError("Unexpected API response") from exc
        if not isinstance(data, dict):
            raise AdapterError("Unexpected API response")
        status = data.get("status")
        if status == "product_error":
            raise AdapterError("Unknown product", ITEM_PAUSE)
        product = data.get("product")
        if status not in ("offer", "no_offer") or not isinstance(product, dict):
            raise AdapterError("Unexpected API response")
        if normalize_ean(str(product.get("ean"))) != ean:
            raise AdapterError("EAN mismatch", ITEM_PAUSE)
        if status == "no_offer":
            return []
        price = str(data.get("price"))
        if (
            data.get("currency") != "eur"
            or not re.fullmatch(r"[0-9]{1,4}\.[0-9]{2}", price)
            or float(price) <= 0
        ):
            raise AdapterError("Price not found", ITEM_PAUSE)
        return [PriceOffer(title=str(product.get("title"))[:300], price=float(price), url=url)]
