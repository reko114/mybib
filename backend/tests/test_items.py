from __future__ import annotations

import pytest
from conftest import CSRF, login

from app.adapters import ADAPTERS
from app.adapters.base import AdapterError, PriceOffer

REBUY_URL = "https://www.rebuy.de/verkaufen/buecher/der-herr-der-ringe_123"


def _create_item(client, **overrides):
    payload = {
        "media_type": "book",
        "title": "Der Herr der Ringe",
        "creator": "J. R. R. Tolkien",
        "identifier": "9783442479226",
        "status": "owned",
    }
    payload.update(overrides)
    response = client.post("/api/items", json=payload, headers=CSRF)
    assert response.status_code == 201, response.text
    return response.json()


def test_items_crud_and_search(client):
    login(client)
    item = _create_item(client)
    item_id = item["id"]
    assert item["title"] == "Der Herr der Ringe"

    assert len(client.get("/api/items").json()) == 1
    assert len(client.get("/api/items", params={"q": "Tolkien"}).json()) == 1
    assert len(client.get("/api/items", params={"q": "unknown"}).json()) == 0
    assert len(client.get("/api/items", params={"status": "wishlist"}).json()) == 0

    updated = client.put(
        f"/api/items/{item_id}",
        json={**item, "title": "Der Herr der Ringe (Band 1)", "status": "sold"},
        headers=CSRF,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "sold"
    assert len(client.get("/api/items", params={"status": "sold"}).json()) == 1

    response = client.delete(f"/api/items/{item_id}", headers=CSRF)
    assert response.status_code == 204
    assert client.get(f"/api/items/{item_id}").status_code == 404


def test_settings_defaults_and_update(client):
    login(client)
    data = client.get("/api/settings").json()
    assert data["enabled_platforms"] == ["rebuy", "momox"]
    assert data["price_check_interval_days"] == 3

    too_short = client.put(
        "/api/settings",
        json={"enabled_platforms": ["rebuy"], "price_check_interval_days": 0},
        headers=CSRF,
    )
    assert too_short.status_code == 422

    response = client.put(
        "/api/settings",
        json={"enabled_platforms": ["rebuy"], "price_check_interval_days": 7},
        headers=CSRF,
    )
    assert response.status_code == 200
    assert response.json()["enabled_platforms"] == ["rebuy"]
    assert response.json()["price_check_interval_days"] == 7


def test_settings_count_automatically_checked_items(client):
    login(client)
    _create_item(client, status="forsale")
    _create_item(client, status="forsale", rebuy_url=REBUY_URL)
    _create_item(client, status="forsale", identifier="")
    _create_item(client, status="owned")
    for platforms, expected in [(["rebuy", "momox"], 2), (["rebuy"], 1), ([], 0)]:
        body = {"enabled_platforms": platforms, "price_check_interval_days": 3}
        data = client.put("/api/settings", json=body, headers=CSRF).json()
        assert data["price_check_items"] == expected


def test_map_and_for_sale_item(client):
    login(client)
    item = _create_item(
        client,
        media_type="map",
        title="Wanderkarte Zugspitze",
        creator="Kompass",
        status="forsale",
    )
    assert item["media_type"] == "map"
    assert item["status"] == "forsale"
    assert len(client.get("/api/items", params={"media_type": "map"}).json()) == 1
    assert len(client.get("/api/items", params={"status": "forsale"}).json()) == 1


def test_manga_disposed_and_extra_fields(client):
    login(client)
    item = _create_item(
        client,
        media_type="manga",
        title="One Piece Band 1",
        status="sold",
        source="Rebuy",
        owner="Carina",
        sale_price=8.5,
        sale_date="2024-05-01",
        buyer="Max",
        invoice_number="INV-2024-001",
    )
    assert item["media_type"] == "manga"
    assert item["status"] == "sold"
    assert item["source"] == "Rebuy"
    assert item["owner"] == "Carina"
    assert item["sale_price"] == 8.5
    assert item["sale_date"] == "2024-05-01"
    assert item["buyer"] == "Max"
    assert item["invoice_number"] == "INV-2024-001"

    disposed = _create_item(
        client,
        title="Alte Zeitschrift",
        status="disposed",
        source="Flohmarkt",
        owner="Carina",
    )
    assert disposed["status"] == "disposed"

    suggestions = client.get("/api/items/suggestions").json()
    assert suggestions["source"] == ["Flohmarkt", "Rebuy"]
    assert suggestions["owner"] == ["Carina"]


def test_default_list_hides_sold_and_disposed(client):
    login(client)
    _create_item(client, title="Owned Item", status="owned")
    _create_item(client, title="Sold Item", status="sold")
    _create_item(client, title="Disposed Item", status="disposed")

    titles = [item["title"] for item in client.get("/api/items").json()]
    assert titles == ["Owned Item"]

    archived_titles = {
        item["title"]
        for item in client.get("/api/items", params={"include_archived": "true"}).json()
    }
    assert archived_titles == {"Owned Item", "Sold Item", "Disposed Item"}

    disposed = client.get("/api/items", params={"status": "disposed"}).json()
    assert [item["title"] for item in disposed] == ["Disposed Item"]
    sold = client.get("/api/items", params={"status": "sold"}).json()
    assert [item["title"] for item in sold] == ["Sold Item"]


def test_price_check_stores_offers_and_fails_soft(client, monkeypatch):
    login(client)
    item = _create_item(client, rebuy_url=REBUY_URL)
    url_item_id = item["id"]

    async def fake_rebuy_search(identifier, url, http_client):
        assert (identifier, url) == ("9783442479226", REBUY_URL)
        return [PriceOffer(title="Der Herr der Ringe", price=7.5, url=url)]

    monkeypatch.setattr(ADAPTERS["rebuy"], "search", fake_rebuy_search)

    response = client.post(f"/api/items/{url_item_id}/prices/check", headers=CSRF)
    assert response.status_code == 200, response.text
    data = response.json()
    by_platform = {r["platform"]: r for r in data["results"]}
    assert by_platform["rebuy"]["status"] == "ok"
    assert by_platform["rebuy"]["offers"][0]["price"] == 7.5
    assert by_platform["momox"]["status"] == "error"
    assert len(data["snapshots"]) == 1

    prices = client.get(f"/api/items/{url_item_id}/prices").json()
    assert len(prices) == 1
    assert prices[0]["platform"] == "rebuy"
    assert prices[0]["price"] == 7.5
    assert prices[0]["source"] == "provider"
    assert set(client.get("/api/settings").json()["price_paused_until"]) == {"rebuy", "momox"}


def test_manual_price_is_labelled_and_does_not_trigger_requests(client):
    login(client)
    item = _create_item(client)
    path = f"/api/items/{item['id']}/prices"
    for amount in [0, -1, 1.234]:
        invalid = client.post(path, json={"platform": "momox", "price": amount}, headers=CSRF)
        assert invalid.status_code == 422
    response = client.post(path, json={"platform": "momox", "price": 1.23}, headers=CSRF)
    assert response.status_code == 201
    (price,) = client.get(path).json()
    assert price["price"] == 1.23 and price["source"] == "manual"
    assert price["currency"] == "EUR" and price["platform"] == "momox"
    assert client.get("/api/settings").json()["price_paused_until"] == {}


@pytest.mark.parametrize("failure", [None, AdapterError("EAN mismatch", 60)])
def test_price_check_without_offer_keeps_last_price(client, monkeypatch, failure):
    login(client)
    item = _create_item(client, rebuy_url=REBUY_URL)
    path = f"/api/items/{item['id']}/prices"
    client.post(path, json={"platform": "rebuy", "price": 3}, headers=CSRF)

    async def no_offer(identifier, url, http_client):
        if failure:
            raise failure
        return []

    monkeypatch.setattr(ADAPTERS["rebuy"], "search", no_offer)
    result = client.post(f"{path}/check", headers=CSRF).json()["results"][0]
    assert result["status"] == ("error" if failure else "no_results")
    assert result["error"] == (str(failure) if failure else None)
    assert [price["price"] for price in client.get(path).json()] == [3]
