from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any

import httpx

USER_AGENT = "mybib/0.1 (+https://github.com/reko114/mybib)"
YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20\d{2})\b")


@dataclass
class MetadataResult:
    identifier: str
    media_type: str
    title: str
    creator: str = ""
    publisher: str = ""
    year: int | None = None
    source: str = ""


def normalize_isbn(value: str) -> str:
    """Validate an ISBN-10/ISBN-13 (EAN-13) and return it as ISBN-13."""
    cleaned = re.sub(r"[^0-9Xx]", "", value or "").upper()
    if len(cleaned) == 10:
        total = 0
        for index, char in enumerate(cleaned):
            if char == "X" and index == 9:
                digit = 10
            elif char.isdigit():
                digit = int(char)
            else:
                raise ValueError("Invalid ISBN-10")
            total += (10 - index) * digit
        if total % 11 != 0:
            raise ValueError("Invalid ISBN-10 checksum")
        base = "978" + cleaned[:9]
    elif len(cleaned) == 13:
        if not cleaned.isdigit():
            raise ValueError("Invalid ISBN-13")
        base = cleaned[:12]
        total13 = sum(
            int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(cleaned)
        )
        if total13 % 10 != 0:
            raise ValueError("Invalid ISBN-13 checksum")
        return cleaned
    else:
        raise ValueError("ISBN/EAN must have 10 or 13 digits")

    total = sum(int(char) * (1 if index % 2 == 0 else 3) for index, char in enumerate(base))
    check = (10 - total % 10) % 10
    return f"{base}{check}"


def parse_year(value: Any) -> int | None:
    if value is None:
        return None
    match = YEAR_RE.search(str(value))
    return int(match.group(1)) if match else None


def _artist_name(item: Any) -> str:
    if not isinstance(item, dict):
        return ""
    if item.get("name"):
        return str(item["name"])
    artist = item.get("artist")
    if isinstance(artist, dict) and artist.get("name"):
        return str(artist["name"])
    return ""


def _parse_open_library(isbn13: str, data: dict[str, Any]) -> MetadataResult | None:
    entry = data.get(f"ISBN:{isbn13}")
    if not isinstance(entry, dict):
        return None
    title = str(entry.get("title") or "").strip()
    if not title:
        return None
    authors = ", ".join(
        str(a.get("name"))
        for a in entry.get("authors") or []
        if isinstance(a, dict) and a.get("name")
    )
    publishers = [p for p in entry.get("publishers") or [] if isinstance(p, dict) and p.get("name")]
    publisher = str(publishers[0]["name"]) if publishers else ""
    return MetadataResult(
        identifier=isbn13,
        media_type="book",
        title=title,
        creator=authors,
        publisher=publisher,
        year=parse_year(entry.get("publish_date")),
        source="Open Library",
    )


def _parse_google_books(isbn13: str, data: dict[str, Any]) -> MetadataResult | None:
    items = data.get("items") or []
    if not items or not isinstance(items[0], dict):
        return None
    info = items[0].get("volumeInfo") or {}
    title = str(info.get("title") or "").strip()
    if not title:
        return None
    subtitle = str(info.get("subtitle") or "").strip()
    if subtitle:
        title = f"{title}: {subtitle}"
    return MetadataResult(
        identifier=isbn13,
        media_type="book",
        title=title,
        creator=", ".join(str(a) for a in info.get("authors") or []),
        publisher=str(info.get("publisher") or ""),
        year=parse_year(info.get("publishedDate")),
        source="Google Books",
    )


def _parse_musicbrainz(isbn13: str, data: dict[str, Any]) -> MetadataResult | None:
    releases = data.get("releases") or []
    if not releases or not isinstance(releases[0], dict):
        return None
    release = releases[0]
    title = str(release.get("title") or "").strip()
    if not title:
        return None
    creators = ", ".join(
        name for name in (_artist_name(item) for item in release.get("artist-credit") or []) if name
    )
    label_info = release.get("label-info") or []
    publisher = ""
    if label_info and isinstance(label_info[0], dict):
        label = label_info[0].get("label")
        if isinstance(label, dict):
            publisher = str(label.get("name") or "")
    return MetadataResult(
        identifier=isbn13,
        media_type="cd",
        title=title,
        creator=creators,
        publisher=publisher,
        year=parse_year(release.get("date")),
        source="MusicBrainz",
    )


def _parse_dnb(isbn13: str, xml_text: str) -> MetadataResult | None:
    """Parse a Deutsche Nationalbibliothek SRU OAI-DC response."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    ns = {
        "srw": "http://www.loc.gov/zing/srw/",
        "dc": "http://purl.org/dc/elements/1.1/",
    }
    count_text = root.findtext("srw:numberOfRecords", namespaces=ns)
    if count_text is None:
        return None
    try:
        if int(count_text.strip()) == 0:
            return None
    except ValueError:
        return None

    titles = [
        (element.text or "").strip()
        for element in root.findall(".//dc:title", ns)
        if (element.text or "").strip()
    ]
    if not titles:
        return None
    title = titles[0].split(" / ")[0].strip().rstrip(" /:;")
    if not title:
        return None

    creators: list[str] = []
    for element in root.findall(".//dc:creator", ns):
        name = re.sub(r"\s*\[[^\]]*\]", "", (element.text or "").strip()).strip()
        if name:
            creators.append(name)

    publishers = [
        (element.text or "").strip()
        for element in root.findall(".//dc:publisher", ns)
        if (element.text or "").strip()
    ]
    publisher = publishers[0].split(" : ")[-1].strip() if publishers else ""

    dates = [
        (element.text or "").strip()
        for element in root.findall(".//dc:date", ns)
        if (element.text or "").strip()
    ]
    year = parse_year(dates[0]) if dates else None

    return MetadataResult(
        identifier=isbn13,
        media_type="book",
        title=title,
        creator=", ".join(creators),
        publisher=publisher,
        year=year,
        source="DNB",
    )


async def _lookup_dnb(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://services.dnb.de/sru/dnb",
        params={
            "version": "1.1",
            "operation": "searchRetrieve",
            "query": f"num={isbn13}",
            "recordSchema": "oai_dc",
            "maximumRecords": 1,
        },
        headers={"User-Agent": USER_AGENT},
    )
    if response.status_code != 200:
        return None
    return _parse_dnb(isbn13, response.text)


async def _lookup_open_library(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://openlibrary.org/api/books",
        params={"bibkeys": f"ISBN:{isbn13}", "format": "json", "jscmd": "data"},
        headers={"User-Agent": USER_AGENT},
    )
    if response.status_code != 200:
        return None
    return _parse_open_library(isbn13, response.json())


async def _lookup_google_books(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://www.googleapis.com/books/v1/volumes",
        params={"q": f"isbn:{isbn13}"},
        headers={"User-Agent": USER_AGENT},
    )
    if response.status_code != 200:
        return None
    return _parse_google_books(isbn13, response.json())


async def _lookup_musicbrainz(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://musicbrainz.org/ws/2/release/",
        params={"query": f"barcode:{isbn13}", "fmt": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
    )
    if response.status_code != 200:
        return None
    return _parse_musicbrainz(isbn13, response.json())


async def lookup_isbn(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    """Best-effort metadata lookup. Sources fail soft and are tried in order."""
    sources = (
        _lookup_open_library,
        _lookup_dnb,
        _lookup_google_books,
        _lookup_musicbrainz,
    )
    for source in sources:
        try:
            result = await source(isbn13, client)
        except Exception:  # noqa: BLE001, S112 - never break adding items
            continue
        if result is not None:
            return result
    return None
