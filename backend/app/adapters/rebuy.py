from urllib.parse import quote_plus

from .base import PriceAdapter


class RebuyAdapter(PriceAdapter):
    name = "rebuy"
    label = "rebuy.de"
    origin = "https://www.rebuy.de"
    selectors = 'a[href*="/verkaufen/i,"]'

    def search_url(self, query: str) -> str:
        return f"{self.origin}/verkaufen/suche?q={quote_plus(query)}"
