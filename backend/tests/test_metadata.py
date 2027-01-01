from __future__ import annotations

import httpx
import pytest
from conftest import CSRF, login

from app.metadata import (
    MetadataResult,
    _parse_dnb,
    _parse_google_books,
    _parse_musicbrainz,
    _parse_open_library,
    normalize_isbn,
)
from app.routers import metadata as metadata_router

ISBN10 = "0306406152"
ISBN13 = "9780306406157"


def test_normalize_isbn():
    assert normalize_isbn(ISBN10) == ISBN13
    assert normalize_isbn("978-0-306-40615-7") == ISBN13
    assert normalize_isbn(ISBN13) == ISBN13
    with pytest.raises(ValueError):
        normalize_isbn("123")
    with pytest.raises(ValueError):
        normalize_isbn("9780306406158")


def test_parse_open_library():
    data = {
        f"ISBN:{ISBN13}": {
            "title": "Test Book",
            "authors": [{"name": "Jane Doe"}, {"name": "John Smith"}],
            "publishers": [{"name": "Test Press"}],
            "publish_date": "March 2002",
        }
    }
    result = _parse_open_library(ISBN13, data)
    assert result is not None
    assert result.title == "Test Book"
    assert result.creator == "Jane Doe, John Smith"
    assert result.publisher == "Test Press"
    assert result.year == 2002
    assert result.media_type == "book"
    assert result.source == "Open Library"


def test_parse_dnb():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">
      <numberOfRecords>1</numberOfRecords>
      <records><record><recordData>
        <dc xmlns="http://www.openarchives.org/OAI/2.0/oai_dc/"
            xmlns:dc="http://purl.org/dc/elements/1.1/">
          <dc:title>Nordkorea : Steinzeitkommunismus und Atomwaffen / Pierre Rigoulot. Aus dem Franz. von Martin Breitfeld</dc:title>
          <dc:creator>Rigoulot, Pierre [Verfasser]</dc:creator>
          <dc:creator>Breitfeld, Martin [Übersetzer]</dc:creator>
          <dc:publisher>Köln : Kiepenheuer und Witsch</dc:publisher>
          <dc:date>2003</dc:date>
        </dc>
      </recordData></record></records>
    </searchRetrieveResponse>"""
    result = _parse_dnb(ISBN13, xml)
    assert result is not None
    assert result.title == "Nordkorea : Steinzeitkommunismus und Atomwaffen"
    assert result.creator == "Rigoulot, Pierre"
    assert result.publisher == "Kiepenheuer und Witsch"
    assert result.year == 2003
    assert result.media_type == "book"
    assert result.source == "DNB"


def test_parse_dnb_no_records():
    xml = """<searchRetrieveResponse xmlns="http://www.loc.gov/zing/srw/">
      <numberOfRecords>0</numberOfRecords></searchRetrieveResponse>"""
    assert _parse_dnb(ISBN13, xml) is None


def test_parse_google_books():
    data = {
        "items": [
            {
                "volumeInfo": {
                    "title": "Test Book",
                    "subtitle": "Subtitle",
                    "authors": ["Jane Doe"],
                    "publisher": "Test Press",
                    "publishedDate": "2002-05-01",
                }
            }
        ]
    }
    result = _parse_google_books(ISBN13, data)
    assert result is not None
    assert result.title == "Test Book: Subtitle"
    assert result.creator == "Jane Doe"
    assert result.year == 2002
    assert result.source == "Google Books"


def test_parse_musicbrainz():
    data = {
        "releases": [
            {
                "title": "Test Album",
                "artist-credit": [{"artist": {"name": "Test Artist"}}],
                "label-info": [{"label": {"name": "Test Label"}}],
                "date": "1999-01-01",
            }
        ]
    }
    result = _parse_musicbrainz(ISBN13, data)
    assert result is not None
    assert result.title == "Test Album"
    assert result.creator == "Test Artist"
    assert result.publisher == "Test Label"
    assert result.year == 1999
    assert result.media_type == "cd"


def test_lookup_endpoint_requires_auth(client):
    assert client.get(f"/api/metadata/isbn/{ISBN13}").status_code == 401


def test_lookup_endpoint_invalid_isbn(client):
    login(client)
    response = client.get("/api/metadata/isbn/123", headers=CSRF)
    assert response.status_code == 400


def test_lookup_endpoint_found(client, monkeypatch):
    login(client)

    async def fake_lookup(isbn13, http_client):
        assert isbn13 == ISBN13
        return MetadataResult(
            identifier=isbn13,
            media_type="book",
            title="Test Book",
            creator="Jane Doe",
            publisher="Test Press",
            year=2002,
            source="Open Library",
        )

    monkeypatch.setattr(metadata_router, "lookup_isbn", fake_lookup)
    response = client.get(f"/api/metadata/isbn/{ISBN10}")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["identifier"] == ISBN13
    assert data["title"] == "Test Book"
    assert data["media_type"] == "book"
    assert data["source"] == "Open Library"


def test_lookup_endpoint_not_found(client, monkeypatch):
    login(client)

    async def fake_lookup(isbn13, http_client):
        return None

    monkeypatch.setattr(metadata_router, "lookup_isbn", fake_lookup)
    response = client.get(f"/api/metadata/isbn/{ISBN13}")
    assert response.status_code == 404


@pytest.mark.parametrize("code", ["bad9780306406157", "03064061X2", "96385075", "036000291453"])
def test_reject_invalid_codes(code):
    with pytest.raises(ValueError):
        normalize_isbn(code)


@pytest.mark.parametrize("code", ["96385074", "036000291452", "4006381333931"])
def test_non_book_codes_only_query_musicbrainz(client, code):
    login(client)

    def respond(request):
        assert request.url.host == "musicbrainz.org"
        assert request.url.params["query"] == f"barcode:{code}"
        return httpx.Response(200, json={"releases": [{"title": "Album", "barcode": code}]})

    client.app.state.http_client_factory = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(respond)
    )
    response = client.get(f"/api/metadata/isbn/{code}")
    assert response.status_code == 200
    assert response.json()["identifier"] == code
    assert response.json()["media_type"] == "cd"


def test_lookup_fallback_and_save(client):
    login(client)
    calls = []

    def respond(request):
        calls.append(request.url.host)
        if request.url.host == "openlibrary.org":
            raise httpx.ReadTimeout("timeout")
        if request.url.host == "services.dnb.de":
            return httpx.Response(200, text="<broken")
        assert request.url.params["q"] == f"isbn:{ISBN13}"
        wrong = {
            "title": "Other",
            "industryIdentifiers": [{"type": "ISBN_13", "identifier": "9783442477401"}],
        }
        right = {
            "title": "Book",
            "authors": ["A" * 350],
            "publishedDate": "2001",
            "industryIdentifiers": [{"type": "ISBN_10", "identifier": ISBN10}],
        }
        return httpx.Response(200, json={"items": [{"volumeInfo": wrong}, {"volumeInfo": right}]})

    client.app.state.http_client_factory = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(respond)
    )
    response = client.get("/api/metadata/isbn/0-306-40615-2")
    assert calls == ["openlibrary.org", "services.dnb.de", "www.googleapis.com"]
    data = response.json()
    assert data.pop("source") == "Google Books"
    assert data["title"] == "Book"
    assert data["year"] == 2001
    saved = client.post("/api/items", headers=CSRF, json=data)
    assert saved.is_success, saved.text
    assert saved.json()["identifier"] == ISBN13
    assert saved.json()["source"] == ""


@pytest.mark.parametrize("status, expected", [(200, 404), (429, 503), (500, 503)])
def test_lookup_no_match_or_outage(client, status, expected):
    login(client)
    client.app.state.http_client_factory = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(lambda request: httpx.Response(status, json={}))
    )
    assert client.get(f"/api/metadata/isbn/{ISBN13}").status_code == expected
