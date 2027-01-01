from __future__ import annotations

import asyncio

import httpx
import pytest

from app.adapters.base import AdapterError, extract_price
from app.adapters.momox import MomoxAdapter
from app.adapters.rebuy import RebuyAdapter


def test_extract_price():
    assert extract_price("7,50 €") == 7.5
    assert extract_price("12.00 EUR") == 12.0
    assert extract_price("kein Preis") is None


def test_rebuy_parse():
    html = """
    <html><body><div class="card">
      <a href="/verkaufen/i,123_der-herr-der-ringe">
        <img alt="Der Herr der Ringe" />
        <span>Der Herr der Ringe</span>
        <span>Ankaufspreis: 7,50 €</span>
      </a>
    </div></body></html>
    """
    offers = RebuyAdapter().parse(html)
    assert len(offers) == 1
    assert offers[0].title == "Der Herr der Ringe"
    assert offers[0].price == 7.5
    assert offers[0].url == "https://www.rebuy.de/verkaufen/i,123_der-herr-der-ringe"


def test_momox_parse():
    html = """
    <html><body><a href="/artikel/456-harry-potter">
      <img alt="Harry Potter" /><span>Harry Potter</span><span>Du erhältst € 4,20</span>
    </a></body></html>
    """
    offers = MomoxAdapter().parse(html)
    assert len(offers) == 1
    assert offers[0].title == "Harry Potter"
    assert offers[0].price == 4.2
    assert offers[0].url == "https://www.momox.at/artikel/456-harry-potter"


def test_reject_retail_unrelated_and_ambiguous_prices():
    assert not RebuyAdapter().parse('<a href="/i,123">Title 12,00 €</a>')
    adapter = MomoxAdapter()
    for html in (
        '<a href="/artikel/123">Title 7,50 €</a>',
        '<a href="/artikel/123">Title Ankaufspreis: 7,50 € UVP 12,00 €</a>',
        '<a href="https://example.com/artikel/123">Title Ankaufspreis 7,50 €</a>',
        '<a href="/artikel/123">Title Ankaufspreis 0,00 €</a>',
        '<a href="/artikel/123">Title</a><span>Ankaufspreis 7,50 €</span>',
    ):
        assert not adapter.parse(html)
    assert not adapter.parse('<a href="/artikel/123">Title Ankaufspreis 7,50 €</a>', "456")


def search(adapter, handler):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await adapter.search("9783442479226", client)

    return asyncio.run(run())


@pytest.mark.parametrize(
    "robots",
    [
        "User-agent: *\nDisallow: /verkaufen/suche",
        "User-agent: *\nDisallow: *?*q=",
        "<html>Just a moment...</html>",
    ],
)
def test_disallowed_search_never_sends_identifier(robots):
    def handler(request):
        assert request.url.path == "/robots.txt" and not request.url.query
        return httpx.Response(200, text=robots)

    with pytest.raises(AdapterError, match="robots.txt"):
        search(RebuyAdapter(), handler)


def test_allowed_lookup_and_retry_after():
    calls = []
    adapter = MomoxAdapter()

    def handler(request):
        calls.append(request.url.path)
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if len(calls) == 2:
            return httpx.Response(
                200,
                text="""<article data-ean="9783442479226">
                <a href="/artikel/123">Title</a>Du erhältst € 1,29</article>""",
            )
        return httpx.Response(429, headers={"Retry-After": "100000"})

    assert search(adapter, handler)[0].price == 1.29
    with pytest.raises(AdapterError) as error:
        search(adapter, handler)
    assert error.value.pause_seconds == 100000
    assert calls == ["/robots.txt", "/suchen", "/suchen"]
