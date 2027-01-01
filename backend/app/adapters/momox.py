from urllib.parse import quote_plus

from .base import PriceAdapter


class MomoxAdapter(PriceAdapter):
    name = "momox"
    label = "momox.at"
    origin = "https://www.momox.at"
    selectors = 'a[href*="/artikel/"], a[href*="/produkt/"]'

    def search_url(self, query: str) -> str:
        return f"{self.origin}/suchen?search={quote_plus(query)}"
