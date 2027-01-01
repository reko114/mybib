from __future__ import annotations

import csv
import io
import math
import re
from datetime import date, datetime
from typing import Any

from pydantic import ValidationError

from .schemas import ItemCreate

HEADER_ALIASES = {
    "title": "title",
    "titel": "title",
    "name": "title",
    "media_type": "media_type",
    "medienart": "media_type",
    "typ": "media_type",
    "type": "media_type",
    "art": "media_type",
    "creator": "creator",
    "autor": "creator",
    "autor_in": "creator",
    "autorin": "creator",
    "interpret_in": "creator",
    "interpret": "creator",
    "author": "creator",
    "artist": "creator",
    "publisher": "publisher",
    "verlag": "publisher",
    "label": "publisher",
    "year": "year",
    "jahr": "year",
    "erscheinungsjahr": "year",
    "identifier": "identifier",
    "isbn": "identifier",
    "ean": "identifier",
    "upc": "identifier",
    "isbn_ean_upc": "identifier",
    "isbn_ean": "identifier",
    "barcode": "identifier",
    "rebuy_url": "rebuy_url",
    "rebuy_link": "rebuy_url",
    "edition": "edition",
    "auflage": "edition",
    "format": "edition",
    "auflage_format": "edition",
    "condition": "condition",
    "zustand": "condition",
    "status": "status",
    "purchase_price": "purchase_price",
    "kaufpreis": "purchase_price",
    "preis": "purchase_price",
    "price": "purchase_price",
    "purchase_date": "purchase_date",
    "kaufdatum": "purchase_date",
    "location": "location",
    "standort": "location",
    "regal": "location",
    "shelf": "location",
    "notes": "notes",
    "notizen": "notes",
    "anmerkung": "notes",
    "anmerkungen": "notes",
    "tags": "tags",
    "tag": "tags",
    "schlagworte": "tags",
    "source": "source",
    "herkunft": "source",
    "origin": "source",
    "owner": "owner",
    "eigentuemer": "owner",
    "eigentuemerin": "owner",
    "eigentuemer_in": "owner",
    "besitzer": "owner",
    "besitzerin": "owner",
    "besitzer_in": "owner",
    "sale_price": "sale_price",
    "verkaufspreis": "sale_price",
    "sale_date": "sale_date",
    "verkaufsdatum": "sale_date",
    "buyer": "buyer",
    "kaeufer": "buyer",
    "kaeuferin": "buyer",
    "kaeufer_in": "buyer",
    "invoice_number": "invoice_number",
    "rechnungsnummer": "invoice_number",
    "rechnung": "invoice_number",
}

MEDIA_TYPE_MAP = {
    "book": "book",
    "buch": "book",
    "dvd": "dvd",
    "bluray": "bluray",
    "blu_ray": "bluray",
    "blu-ray": "bluray",
    "blu ray": "bluray",
    "cd": "cd",
    "game": "game",
    "spiel": "game",
    "manga": "manga",
    "map": "map",
    "karte": "map",
    "landkarte": "map",
    "wanderkarte": "map",
    "other": "other",
    "sonstiges": "other",
}

STATUS_MAP = {
    "owned": "owned",
    "besitz": "owned",
    "wishlist": "wishlist",
    "wunsch": "wishlist",
    "wunschliste": "wishlist",
    "forsale": "forsale",
    "for_sale": "forsale",
    "for sale": "forsale",
    "zu_verkaufen": "forsale",
    "zu verkaufen": "forsale",
    "verkaufen": "forsale",
    "sold": "sold",
    "verkauft": "sold",
    "lent": "lent",
    "verliehen": "lent",
    "disposed": "disposed",
    "entsorgt": "disposed",
}

CONDITION_MAP = {
    "used": "used",
    "gebraucht": "used",
    "like_new": "like_new",
    "like new": "like_new",
    "wie_neu": "like_new",
    "wie neu": "like_new",
    "new": "new",
    "neu": "new",
    "damaged": "damaged",
    "beschaedigt": "damaged",
    "beschädigt": "damaged",
}


def normalize_header(value: str) -> str:
    text = (
        value.strip()
        .lower()
        .replace("ä", "ae")
        .replace("ö", "oe")
        .replace("ü", "ue")
        .replace("ß", "ss")
    )
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def _map_value(value: str, mapping: dict[str, str], default: str) -> str:
    text = value.strip()
    if not text:
        return default
    return mapping.get(text.lower(), text.lower())


def parse_price(value: str) -> float:
    text = value.strip().replace("€", "").replace("EUR", "").replace(" ", "")
    if not text:
        raise ValueError("Invalid purchase_price")
    if "," in text and "." in text:
        if re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d+", text):
            text = text.replace(".", "").replace(",", ".")
        elif re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d+", text):
            text = text.replace(",", "")
        else:
            raise ValueError("Invalid price")
    else:
        text = text.replace(",", ".")
    try:
        price = float(text)
    except ValueError as exc:
        raise ValueError("Invalid price") from exc
    if not math.isfinite(price):
        raise ValueError("Invalid price")
    return price


def parse_date(value: str) -> date:
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError("Invalid purchase_date (use YYYY-MM-DD or DD.MM.YYYY)")


def _format_validation_error(exc: ValidationError) -> str:
    parts = []
    for error in exc.errors():
        location = ".".join(str(part) for part in error.get("loc", ()))
        parts.append(
            f"{location}: {error.get('msg', 'invalid')}"
            if location
            else str(error.get("msg", "invalid"))
        )
    return "; ".join(parts)


def build_payload(data: dict[str, str]) -> ItemCreate:
    title = data.get("title", "").strip()
    if not title:
        raise ValueError("Missing title")

    year: int | None = None
    year_text = data.get("year", "").strip()
    if year_text:
        try:
            year = int(year_text)
        except ValueError as exc:
            raise ValueError("Invalid year") from exc

    purchase_price: float | None = None
    price_text = data.get("purchase_price", "").strip()
    if price_text:
        purchase_price = parse_price(price_text)

    purchase_date: date | None = None
    date_text = data.get("purchase_date", "").strip()
    if date_text:
        purchase_date = parse_date(date_text)

    sale_price: float | None = None
    sale_price_text = data.get("sale_price", "").strip()
    if sale_price_text:
        sale_price = parse_price(sale_price_text)

    sale_date: date | None = None
    sale_date_text = data.get("sale_date", "").strip()
    if sale_date_text:
        sale_date = parse_date(sale_date_text)

    condition = _map_value(data.get("condition", ""), CONDITION_MAP, "used")

    return ItemCreate(
        media_type=_map_value(data.get("media_type", ""), MEDIA_TYPE_MAP, "book"),
        title=title,
        creator=data.get("creator", "").strip(),
        publisher=data.get("publisher", "").strip(),
        year=year,
        identifier=data.get("identifier", "").strip(),
        rebuy_url=data.get("rebuy_url", "").strip(),
        edition=data.get("edition", "").strip(),
        condition=condition[:30],
        status=_map_value(data.get("status", ""), STATUS_MAP, "owned"),
        purchase_price=purchase_price,
        purchase_date=purchase_date,
        location=data.get("location", "").strip(),
        notes=data.get("notes", "").strip(),
        tags=data.get("tags", "").strip(),
        source=data.get("source", "").strip(),
        owner=data.get("owner", "").strip(),
        sale_price=sale_price,
        sale_date=sale_date,
        buyer=data.get("buyer", "").strip(),
        invoice_number=data.get("invoice_number", "").strip(),
    )


def parse_csv_import(text: str) -> tuple[list[ItemCreate], list[dict[str, Any]]]:
    try:
        return _parse_rows(text)
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV: {exc}") from exc


def _parse_rows(text: str) -> tuple[list[ItemCreate], list[dict[str, Any]]]:
    if not text.strip():
        raise ValueError("CSV file is empty")

    header_line = text.splitlines()[0]
    delimiter_counts = {delimiter: header_line.count(delimiter) for delimiter in (";", ",", "\t")}
    delimiter = max(delimiter_counts, key=lambda key: delimiter_counts[key])
    if delimiter_counts[delimiter] == 0:
        delimiter = ","

    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter, strict=True)
    if not reader.fieldnames:
        raise ValueError("CSV file has no header row")

    header_map: dict[str, str] = {}
    used_fields: set[str] = set()
    for raw_name in reader.fieldnames:
        field = HEADER_ALIASES.get(normalize_header(raw_name or ""))
        if field and field not in used_fields:
            header_map[raw_name] = field
            used_fields.add(field)
    if "title" not in used_fields:
        raise ValueError("CSV must contain a title/titel column")

    items: list[ItemCreate] = []
    errors: list[dict[str, Any]] = []
    for row_number, raw_row in enumerate(reader, start=2):
        if None in raw_row:
            errors.append({"row": row_number, "message": "Too many columns"})
            continue
        if not any((value or "").strip() for value in raw_row.values() if isinstance(value, str)):
            continue
        data: dict[str, str] = {}
        for raw_column, field in header_map.items():
            value = raw_row.get(raw_column)
            data[field] = value.strip() if isinstance(value, str) else ""
        try:
            items.append(build_payload(data))
        except ValidationError as exc:
            errors.append({"row": row_number, "message": _format_validation_error(exc)})
        except ValueError as exc:
            errors.append({"row": row_number, "message": str(exc)})
    return items, errors
