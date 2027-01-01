from __future__ import annotations

from .base import AdapterError, PriceAdapter, PriceOffer
from .momox import MomoxAdapter
from .rebuy import RebuyAdapter

ADAPTERS: dict[str, PriceAdapter] = {
    "rebuy": RebuyAdapter(),
    "momox": MomoxAdapter(),
}

DEFAULT_PLATFORMS = ["rebuy", "momox"]


def get_adapter(name: str) -> PriceAdapter | None:
    return ADAPTERS.get(name)


__all__ = [
    "ADAPTERS",
    "DEFAULT_PLATFORMS",
    "AdapterError",
    "PriceAdapter",
    "PriceOffer",
    "get_adapter",
]
