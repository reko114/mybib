from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator

MediaType = Literal["book", "dvd", "bluray", "cd", "game", "manga", "map", "other"]
ItemStatus = Literal["owned", "wishlist", "forsale", "sold", "lent", "disposed"]
Platform = Literal["rebuy", "momox"]


class ItemBase(BaseModel):
    media_type: MediaType = "book"
    title: str = Field(min_length=1, max_length=500)
    creator: str = Field(default="", max_length=300)
    publisher: str = Field(default="", max_length=300)
    year: int | None = Field(default=None, ge=0, le=3000)
    identifier: str = Field(default="", max_length=64)
    rebuy_url: str = Field(default="", max_length=500)
    edition: str = Field(default="", max_length=120)
    condition: str = Field(default="used", max_length=30)
    status: ItemStatus = "owned"
    purchase_price: float | None = Field(default=None, ge=0)
    purchase_date: date | None = None
    location: str = Field(default="", max_length=200)
    notes: str = ""
    tags: str = Field(default="", max_length=300)
    source: str = Field(default="", max_length=200)
    owner: str = Field(default="", max_length=200)
    sale_price: float | None = Field(default=None, ge=0)
    sale_date: date | None = None
    buyer: str = Field(default="", max_length=200)
    invoice_number: str = Field(default="", max_length=120)

    @field_validator("rebuy_url")
    @classmethod
    def check_rebuy_url(cls, value: str) -> str:
        """Only selling pages: the server requests this URL. Drops query and fragment."""
        value = value.strip()
        if not value:
            return ""
        parts = urlsplit(value)
        if (
            parts.scheme != "https"
            or parts.netloc.lower() not in ("rebuy.de", "www.rebuy.de")
            or not re.fullmatch(r"/verkaufen/[A-Za-z0-9-]+/[A-Za-z0-9._~%-]+_[0-9]+", parts.path)
        ):
            raise ValueError("Expected https://www.rebuy.de/verkaufen/<category>/<title>_<id>")
        return "https://www.rebuy.de" + parts.path


class ItemCreate(ItemBase):
    pass


class ItemUpdate(ItemBase):
    pass


class ItemRead(ItemBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    cover_url: str | None = None
    created_at: datetime
    updated_at: datetime


class ManualPrice(BaseModel):
    platform: Platform
    price: float = Field(gt=0, le=9999.99, multiple_of=0.01, allow_inf_nan=False)


class ManualPlatform(BaseModel):
    platform: Platform


class DueItem(BaseModel):
    id: int
    title: str
    identifier: str
    last_price: float | None
    last_price_at: datetime | None


class PriceSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    item_id: int
    source: Literal["legacy", "provider", "manual"]
    platform: str
    price: float
    currency: str
    condition: str
    url: str
    available: bool
    fetched_at: datetime


class PriceOfferRead(BaseModel):
    title: str
    price: float
    currency: str
    condition: str = ""
    url: str = ""
    available: bool = True


class PriceCheckPlatformResult(BaseModel):
    platform: str
    status: Literal["ok", "no_results", "no_link", "error", "disabled"]
    error: str | None = None
    offers: list[PriceOfferRead] = Field(default_factory=list)


class PriceCheckResponse(BaseModel):
    results: list[PriceCheckPlatformResult]
    snapshots: list[PriceSnapshotRead] = Field(default_factory=list)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1)


class AuthStatus(BaseModel):
    authenticated: bool
    password_configured: bool = True
    has_passkeys: bool = False


class ChallengeResponse(BaseModel):
    challenge_id: str
    options: dict[str, Any]


class PasskeyRegisterVerifyRequest(BaseModel):
    challenge_id: str
    credential: dict[str, Any]
    name: str = Field(default="Passkey", max_length=120)


class PasskeyLoginVerifyRequest(BaseModel):
    challenge_id: str
    credential: dict[str, Any]


class PasskeyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    created_at: datetime
    last_used_at: datetime | None


class AppSettingsRead(BaseModel):
    enabled_platforms: list[str]
    price_check_interval_days: int
    price_paused_until: dict[str, datetime]
    price_check_items: int


class AppSettingsUpdate(BaseModel):
    enabled_platforms: list[Platform]
    price_check_interval_days: int = Field(ge=1, le=30)


class CsvImportError(BaseModel):
    row: int
    message: str


class CsvImportResult(BaseModel):
    imported: int
    failed: int
    errors: list[CsvImportError] = Field(default_factory=list)


class SuggestionsResponse(BaseModel):
    source: list[str] = Field(default_factory=list)
    owner: list[str] = Field(default_factory=list)


class IsbnLookupResponse(BaseModel):
    identifier: str
    media_type: MediaType
    title: str
    creator: str = ""
    publisher: str = ""
    year: int | None = None
    source: str = ""


class Message(BaseModel):
    message: str
