from __future__ import annotations

import asyncio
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


class MetadataUnavailable(Exception):
    """No provider returned a usable response."""


def normalize_isbn(value: str) -> str:
    """Convert ISBN-10 to ISBN-13; preserve valid EAN and UPC-A codes."""
    cleaned = re.sub(r"[\s-]", "", value).upper()
    if not re.fullmatch(r"[0-9]{9}[0-9X]|[0-9]{8}|[0-9]{12,13}", cleaned):
        raise ValueError("Invalid ISBN/EAN/UPC")
    if len(cleaned) == 10:
        total = sum((10 - i) * (10 if c == "X" else int(c)) for i, c in enumerate(cleaned))
        if total % 11 != 0:
            raise ValueError("Invalid ISBN-10 checksum")
        base = "978" + cleaned[:9]
    else:
        base = cleaned[:-1]
    total = sum(int(c) * (3 if i % 2 == 0 else 1) for i, c in enumerate(reversed(base)))
    check = -total % 10
    if len(cleaned) != 10 and check != int(cleaned[-1]):
        raise ValueError("Invalid barcode checksum")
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
    for item in data.get("items") or []:
        info = item.get("volumeInfo") if isinstance(item, dict) else None
        if not isinstance(info, dict):
            continue
        title = str(info.get("title") or "").strip()
        codes = [
            code.get("identifier")
            for code in info.get("industryIdentifiers") or []
            if isinstance(code, dict) and code.get("type") in ("ISBN_10", "ISBN_13")
        ]
        if title and (not codes or any(_matches_isbn(code, isbn13) for code in codes)):
            break
    else:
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


def _matches_isbn(code: Any, isbn13: str) -> bool:
    try:
        return isinstance(code, str) and normalize_isbn(code) == isbn13
    except ValueError:
        return False


def _parse_musicbrainz(isbn13: str, data: dict[str, Any]) -> MetadataResult | None:
    releases = data.get("releases") or []
    if not releases or not isinstance(releases[0], dict):
        return None
    release = releases[0]
    if release.get("barcode") and str(release["barcode"]).zfill(13) != isbn13.zfill(13):
        return None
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
    root = ET.fromstring(xml_text)
    ns = {
        "srw": "http://www.loc.gov/zing/srw/",
        "dc": "http://purl.org/dc/elements/1.1/",
    }
    count_text = root.findtext("srw:numberOfRecords", namespaces=ns)
    if count_text is None:
        raise ValueError("Missing SRU result count")
    if int(count_text.strip()) == 0:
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
    authors: list[str] = []
    for element in root.findall(".//dc:creator", ns):
        name = re.sub(r"\s*\[[^\]]*\]", "", (element.text or "").strip()).strip()
        if name:
            creators.append(name)
            if "[Verfasser" in (element.text or ""):
                authors.append(name)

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
        creator=", ".join(authors or creators),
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
    response.raise_for_status()
    return _parse_dnb(isbn13, response.text)


async def _lookup_open_library(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://openlibrary.org/api/books",
        params={"bibkeys": f"ISBN:{isbn13}", "format": "json", "jscmd": "data"},
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    return _parse_open_library(isbn13, response.json())


async def _lookup_google_books(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://www.googleapis.com/books/v1/volumes",
        params={"q": f"isbn:{isbn13}"},
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    return _parse_google_books(isbn13, response.json())


async def _lookup_musicbrainz(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    response = await client.get(
        "https://musicbrainz.org/ws/2/release/",
        params={"query": f"barcode:{isbn13}", "fmt": "json", "limit": 1},
        headers={"User-Agent": USER_AGENT},
    )
    response.raise_for_status()
    return _parse_musicbrainz(isbn13, response.json())


async def lookup_isbn(isbn13: str, client: httpx.AsyncClient) -> MetadataResult | None:
    """Best-effort metadata lookup. Sources fail soft and are tried in order."""
    sources = [_lookup_musicbrainz]
    if len(isbn13) == 13 and isbn13.startswith(("978", "979")):
        sources = [_lookup_open_library, _lookup_dnb, _lookup_google_books, *sources]
    responded = False
    for source in sources:
        try:
            async with asyncio.timeout(8):
                result = await source(isbn13, client)
        except (
            httpx.HTTPError,
            TimeoutError,
            ET.ParseError,
            ValueError,
            TypeError,
            LookupError,
            AttributeError,
        ):
            continue
        responded = True
        if result is not None:
            return result
    if not responded:
        raise MetadataUnavailable
    return None
