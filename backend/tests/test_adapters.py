from __future__ import annotations

from app.adapters.base import extract_price
from app.adapters.momox import MomoxAdapter
from app.adapters.rebuy import RebuyAdapter


def test_extract_price():
    assert extract_price("7,50 €") == 7.5
    assert extract_price("12.00 EUR") == 12.0
    assert extract_price("kein Preis") is None


def test_rebuy_parse():
    html = """
    <html><body><div class="card">
      <a href="/i,123_der-herr-der-ringe">
        <img alt="Der Herr der Ringe" />
        <span>Der Herr der Ringe</span>
        <span>7,50 €</span>
      </a>
    </div></body></html>
    """
    offers = RebuyAdapter().parse(html)
    assert len(offers) == 1
    assert offers[0].title == "Der Herr der Ringe"
    assert offers[0].price == 7.5
    assert offers[0].url == "https://www.rebuy.de/i,123_der-herr-der-ringe"


def test_momox_parse():
    html = """
    <html><body><a href="/artikel/456-harry-potter">
      <img alt="Harry Potter" /><span>Harry Potter</span><span>4,20 €</span>
    </a></body></html>
    """
    offers = MomoxAdapter().parse(html)
    assert len(offers) == 1
    assert offers[0].title == "Harry Potter"
    assert offers[0].price == 4.2
    assert offers[0].url == "https://www.momox.at/artikel/456-harry-potter"
