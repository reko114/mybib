from __future__ import annotations

import asyncio
import json

import httpx
import pytest
from pydantic import ValidationError

from app.adapters.base import AdapterError, extract_price, normalize_ean
from app.adapters.momox import MomoxAdapter
from app.adapters.rebuy import RebuyAdapter
from app.schemas import ItemCreate

URL = "https://www.rebuy.de/verkaufen/nintendo-switch/super-mario-bros-wonder_15188199"
EAN = "0045496479770"
ROBOTS = "User-agent: *\nDisallow: /verkaufen/suche\nDisallow: */api\nDisallow: *?*q="
PRICE = """<div class="price-box"> Unser Angebot
  <div class="ry-h3" data-cy="product-price"> 21,69 € </div></div>
  <button data-cy="add-to-cart-button"> In die Versandbox </button>"""
NOT_BOUGHT = """<button class="ry-btn disabled" data-cy="add-to-cart-button" disabled="">
  In die Versandbox </button>"""


def page(box=PRICE, codes='0045496479<span class="font-weight-bold">770</span><!-- -->'):
    """Reduced from real rebuy selling pages, fetched 2027-01-01."""
    return f"""<html><body><div data-cy="product-information">
      <h1> Super Mario Bros. Wonder <span> - gebraucht verkaufen </span></h1>
      <div data-cy="ean-isbn-identifiers"> EAN/ISBN: <!--ngtns--> {codes} </div></div>
      <div data-cy="price-box">{box}</div>
      <aside>Unser Angebot 99,00 €</aside></body></html>"""


def test_extract_price():
    assert extract_price("7,50 €") == 7.5
    assert extract_price("12.00 EUR") == 12.0
    assert extract_price("kein Preis") is None


def test_normalize_ean():
    assert normalize_ean("3-446-23489-6") == "9783446234895"
    assert normalize_ean("045496479770") == EAN
    assert normalize_ean("978 3446234895") == "9783446234895"
    assert normalize_ean("Herr der Ringe") == ""


def test_rebuy_offer():
    (offer,) = RebuyAdapter().parse(page(), EAN, URL)
    assert (offer.title, offer.price, offer.url) == ("Super Mario Bros. Wonder", 21.69, URL)


def test_rebuy_not_bought_with_isbn10_and_isbn13():
    codes = "3446234<span>896</span> ,  9783446234<span>895</span>"
    assert RebuyAdapter().parse(page(NOT_BOUGHT, codes), "9783446234895", URL) == []


@pytest.mark.parametrize(
    ("html", "message", "pause"),
    [
        (page(codes="4020628601<span>386</span>"), "EAN mismatch", 60),
        (page("<button data-cy='add-to-cart-button'>In die Versandbox</button>"), "Price not", 60),
        (page(PRICE.replace("21,69", "0,00")), "Price not found", 60),
        (page(PRICE.replace("Unser Angebot", "Kaufen")), "Price not found", 60),
        ("<html>Wir testen, dass du kein Roboter bist.</html>", "Browser verification", 86400),
        ("<html>Neue Seite</html>", "Unexpected page layout", 60),
    ],
)
def test_rebuy_never_guesses(html, message, pause):
    with pytest.raises(AdapterError, match=message) as error:
        RebuyAdapter().parse(html, EAN, URL)
    assert error.value.pause_seconds == pause


def search(adapter, handler, identifier=EAN):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await adapter.search(identifier, URL, client)

    return asyncio.run(run())


@pytest.mark.parametrize(
    "robots", ["User-agent: *\nDisallow: /verkaufen/", "<html>Just a moment...</html>"]
)
def test_disallowed_page_is_never_requested(robots):
    def handler(request):
        assert request.url.path == "/robots.txt"
        return httpx.Response(200, text=robots)

    with pytest.raises(AdapterError, match="robots.txt"):
        search(RebuyAdapter(), handler)


def test_missing_ean_sends_nothing():
    def handler(request):
        raise AssertionError("no request expected")

    with pytest.raises(AdapterError, match="ISBN/EAN/UPC"):
        search(RebuyAdapter(), handler, "")


def test_fetch_caches_robots_and_honors_retry_after():
    calls = []
    adapter = RebuyAdapter()
    replies = iter(
        [
            httpx.Response(200, text=ROBOTS),
            httpx.Response(200, text=page()),
            httpx.Response(404),
            httpx.Response(429, headers={"Retry-After": "100000"}),
        ]
    )

    def handler(request):
        calls.append(str(request.url))
        return next(replies)

    assert search(adapter, handler)[0].price == 21.69
    with pytest.raises(AdapterError, match="Product page not found") as error:
        search(adapter, handler)
    assert error.value.pause_seconds == 60
    with pytest.raises(AdapterError) as error:
        search(adapter, handler)
    assert error.value.pause_seconds == 100000
    assert calls == ["https://www.rebuy.de/robots.txt", URL, URL, URL]


def test_rebuy_url_is_normalized_and_restricted():
    assert ItemCreate(title="T", rebuy_url=f" {URL}?ref=x#top ").rebuy_url == URL
    assert ItemCreate(title="T").rebuy_url == ""
    for url in (
        "http://www.rebuy.de/verkaufen/buecher/x_1",
        "https://www.rebuy.de.example.com/verkaufen/buecher/x_1",
        "https://user@www.rebuy.de/verkaufen/buecher/x_1",
        "https://www.rebuy.de:8443/verkaufen/buecher/x_1",
        "https://www.rebuy.de/verkaufen/suche?query=123",
        "https://www.rebuy.de/kaufen/buecher/x_1",
        "https://127.0.0.1/verkaufen/buecher/x_1",
    ):
        with pytest.raises(ValidationError):
            ItemCreate(title="T", rebuy_url=url)


BOOK = "9780066620732"


def momox(status="offer", price="4.00", currency="eur", ean=BOOK):
    """Reduced from real momox responses, recorded 2027-01-01."""
    product = {"ean": ean, "type": "book", "title": "Just for Fun"} if ean else None
    return json.dumps({"status": status, "price": price, "currency": currency, "product": product})


def test_momox_offer_sends_one_identified_request_without_cookies():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, text=momox())

    (offer,) = search(MomoxAdapter(), handler, "0-06-662073-2")
    assert (offer.title, offer.price) == ("Just for Fun", 4.0)
    assert offer.url == f"https://www.momox.at/offer/{BOOK}"
    (request,) = calls
    assert str(request.url) == f"https://api.momox.de/api/v4/media/offer/?ean={BOOK}"
    assert request.headers["User-Agent"].startswith("mybib/")
    assert request.headers["X-MARKETPLACE-ID"] == "momox_at"
    assert "Cookie" not in request.headers


def test_momox_no_offer():
    assert MomoxAdapter().parse(momox("no_offer", None), BOOK, "") == []


@pytest.mark.parametrize(
    ("body", "message", "pause"),
    [
        (momox("product_error", None, ean=None), "Unknown product", 60),
        (momox(ean="9783740823269"), "EAN mismatch", 60),
        (momox("no_offer", None, ean="9783740823269"), "EAN mismatch", 60),
        (momox(price="0.00"), "Price not found", 60),
        (momox(price=None), "Price not found", 60),
        (momox(currency="chf"), "Price not found", 60),
        (momox("something_new"), "Unexpected API response", 3600),
        ("[]", "Unexpected API response", 3600),
        ("<html>", "Unexpected API response", 3600),
    ],
)
def test_momox_never_guesses(body, message, pause):
    with pytest.raises(AdapterError, match=message) as error:
        MomoxAdapter().parse(body, BOOK, "")
    assert error.value.pause_seconds == pause


@pytest.mark.parametrize("status", [401, 403, 404, 429])
def test_momox_pauses_a_day_when_refused(status):
    with pytest.raises(AdapterError) as error:
        search(MomoxAdapter(), lambda request: httpx.Response(status), BOOK)
    assert error.value.pause_seconds == 86400


def test_momox_invalid_identifier_sends_nothing():
    def handler(request):
        raise AssertionError("no request expected")

    with pytest.raises(AdapterError, match="ISBN/EAN/UPC"):
        search(MomoxAdapter(), handler, "Herr der Ringe")
