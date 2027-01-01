from __future__ import annotations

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
