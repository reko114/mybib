from .base import PriceAdapter


class MomoxAdapter(PriceAdapter):
    """Link-only: momox.at answers automated requests with a Cloudflare challenge."""

    name = "momox"
    label = "momox.at"
    origin = "https://www.momox.at"
    automatic = False
