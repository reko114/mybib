from datetime import datetime, timedelta

import httpx
from conftest import CSRF, login
from sqlalchemy import select

from app import prices
from app.adapters import ADAPTERS, AdapterError, PriceOffer
from app.models import Item, PriceAttempt, PriceSnapshot
from app.settings_store import set_check_interval, set_enabled_platforms


def test_fifty_items_one_per_tick_and_interval(client, monkeypatch):
    state = client.app.state
    now = datetime(2027, 1, 1)
    calls = []

    async def search(query, client):
        calls.append(query)
        return []

    monkeypatch.setattr(prices, "utcnow", lambda: now)
    monkeypatch.setattr(ADAPTERS["rebuy"], "search", search)
    state.http_client_factory = lambda timeout: httpx.AsyncClient(trust_env=False)
    with state.SessionLocal() as db:
        set_check_interval(db, 3)
        set_enabled_platforms(db, ["rebuy"])
        for status in ("owned", "lent", "sold", "disposed", "wishlist"):
            db.add(Item(title="Skip", identifier="9783442479226", status=status))
        db.add(Item(title="Skip", status="forsale", identifier="  "))
        for i in range(50):
            db.add(Item(title="Test", status="forsale", identifier=str(9780000000000 + i)))
        db.commit()
    start = now
    for i in range(50):
        client.portal.call(prices.run_due, state)
        assert len(calls) == i + 1
        now += timedelta(seconds=prices.TICK_SECONDS)
    assert len(set(calls)) == 50
    now = start + timedelta(days=3, seconds=-1)
    client.portal.call(prices.run_due, state)
    assert len(calls) == 50
    now += timedelta(seconds=1)
    client.portal.call(prices.run_due, state)
    assert calls[50] == calls[0]


def test_platform_pause_shared_with_manual_and_snapshot_cascade(client, monkeypatch):
    login(client)
    state = client.app.state
    now = datetime(2027, 1, 1)
    calls = []

    async def blocked(query, client):
        calls.append(query)
        raise AdapterError("HTTP 403", 86400)

    async def found(query, client):
        return [PriceOffer(title="Title", price=2.1)]

    monkeypatch.setattr(prices, "utcnow", lambda: now)
    monkeypatch.setattr(ADAPTERS["rebuy"], "search", blocked)
    monkeypatch.setattr(ADAPTERS["momox"], "search", found)
    with state.SessionLocal() as db:
        db.add_all(Item(title="Title", status="forsale", identifier=str(i)) for i in [12345678, 12345679])
        db.commit()
    response = client.post("/api/items/1/prices/check", headers=CSRF)
    assert response.json()["snapshots"][0]["price"] == 2.1
    now += timedelta(minutes=20)
    client.portal.call(prices.run_due, state)
    assert calls == ["12345678"]
    assert client.get("/api/items/2/prices").json()[0]["platform"] == "momox"
    assert client.delete("/api/items/1", headers=CSRF).status_code == 204
    with state.SessionLocal() as db:
        assert not db.scalar(select(PriceAttempt).where(PriceAttempt.item_id == 1))
        assert not db.scalar(select(PriceSnapshot).where(PriceSnapshot.item_id == 1))
    now += timedelta(days=1)
    client.portal.call(prices.run_due, state)
    assert calls == ["12345678", "12345679"]


def test_discard_stale_result(client, monkeypatch):
    login(client)
    state = client.app.state
    with state.SessionLocal() as db:
        db.add(Item(title="Old"))
        db.commit()

    async def changed(query, http_client):
        with state.SessionLocal() as db:
            db.get(Item, 1).title = "New"
            db.commit()
        return [PriceOffer(title=query, price=1.0)]

    monkeypatch.setattr(ADAPTERS["rebuy"], "search", changed)
    assert client.post("/api/items/1/prices/check", headers=CSRF).status_code == 409
    assert client.get("/api/items/1/prices").json() == []
