import asyncio
from datetime import datetime, timedelta

import httpx
import pytest
from conftest import CSRF, login
from sqlalchemy import select

from app import prices
from app.adapters import ADAPTERS, AdapterError, PriceOffer
from app.models import Item, PriceAttempt, PriceSnapshot, Setting
from app.settings_store import set_check_interval, set_enabled_platforms

LINK = "https://www.rebuy.de/verkaufen/buecher/titel_1"


def test_fifty_items_one_per_tick_and_interval(client, monkeypatch):
    state = client.app.state
    now = datetime(2027, 1, 1)
    calls = []

    async def search(identifier, url, client):
        calls.append(identifier)
        return []

    monkeypatch.setattr(prices, "utcnow", lambda: now)
    monkeypatch.setattr(ADAPTERS["rebuy"], "search", search)
    state.http_client_factory = lambda timeout: httpx.AsyncClient(trust_env=False)
    with state.SessionLocal() as db:
        set_check_interval(db, 3)
        set_enabled_platforms(db, ["rebuy"])
        for status in ("owned", "lent", "sold", "disposed", "wishlist"):
            db.add(Item(title="Skip", identifier="9783442479226", status=status, rebuy_url=LINK))
        db.add(Item(title="Skip", status="forsale", identifier="  ", rebuy_url=LINK))
        db.add(Item(title="No link", status="forsale", identifier="9783442479226"))
        for i in range(50):
            code = str(9780000000000 + i)
            db.add(Item(title="Test", status="forsale", identifier=code, rebuy_url=LINK))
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
    replies = iter([[PriceOffer(title="Title", price=2.1)], AdapterError("HTTP 403", 86400), []])

    async def search(identifier, url, client):
        calls.append(identifier)
        reply = next(replies)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(prices, "utcnow", lambda: now)
    monkeypatch.setattr(ADAPTERS["rebuy"], "search", search)
    with state.SessionLocal() as db:
        set_enabled_platforms(db, ["rebuy"])
        for i in range(12345678, 12345681):
            db.add(Item(title="Title", status="forsale", identifier=str(i), rebuy_url=LINK))
        db.commit()
    response = client.post("/api/items/1/prices/check", headers=CSRF)
    assert response.json()["snapshots"][0]["price"] == 2.1
    now += timedelta(minutes=20)
    client.portal.call(prices.run_due, state)
    now += timedelta(minutes=20)
    client.portal.call(prices.run_due, state)
    results = client.post("/api/items/3/prices/check", headers=CSRF).json()["results"]
    assert results[0]["error"] == "Platform temporarily paused"
    assert calls == ["12345678", "12345679"]
    assert client.delete("/api/items/1", headers=CSRF).status_code == 204
    with state.SessionLocal() as db:
        assert not db.scalar(select(PriceAttempt).where(PriceAttempt.item_id == 1))
        assert not db.scalar(select(PriceSnapshot).where(PriceSnapshot.item_id == 1))
    now += timedelta(days=1)
    client.portal.call(prices.run_due, state)
    assert calls == ["12345678", "12345679", "12345680"]


def test_without_link_nothing_is_requested_or_paused(client):
    login(client)
    state = client.app.state

    def refuse(request):
        raise AssertionError("no request expected")

    state.http_client_factory = lambda timeout: httpx.AsyncClient(
        transport=httpx.MockTransport(refuse)
    )
    with state.SessionLocal() as db:
        set_enabled_platforms(db, ["rebuy"])
        db.add(Item(title="Title", status="forsale", identifier="9783442479226"))
        db.commit()
    results = client.post("/api/items/1/prices/check", headers=CSRF).json()["results"]
    assert {r["platform"]: r["status"] for r in results} == {
        "rebuy": "no_link",
        "momox": "disabled",
    }
    with state.SessionLocal() as db:
        assert not db.scalar(select(PriceAttempt))
        assert not db.scalar(select(Setting).where(Setting.key.startswith("price_resume_")))


def test_scheduler_waits_four_to_six_minutes(monkeypatch):
    delays = []

    async def sleep(seconds):
        delays.append(seconds)
        if len(delays) > 50:
            raise asyncio.CancelledError

    async def run_due(state):
        pass

    monkeypatch.setattr(prices.asyncio, "sleep", sleep)
    monkeypatch.setattr(prices, "run_due", run_due)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(prices.schedule_prices(None))
    assert all(240 <= delay <= 360 for delay in delays)
    assert len(set(delays)) > 1


def test_momox_is_scheduled_without_rebuy_link(client, monkeypatch):
    state = client.app.state
    calls = []

    async def search(identifier, url, client):
        calls.append(identifier)
        return [PriceOffer(title="Title", price=4.0)]

    monkeypatch.setattr(ADAPTERS["momox"], "search", search)
    with state.SessionLocal() as db:
        db.add(Item(title="Owned", status="owned", identifier="9783442479226"))
        db.add(Item(title="Title", status="forsale", identifier="9780066620732"))
        db.commit()
    client.portal.call(prices.run_due, state)
    client.portal.call(prices.run_due, state)
    assert calls == ["9780066620732"]
    with state.SessionLocal() as db:
        (snapshot,) = db.scalars(select(PriceSnapshot)).all()
        assert (snapshot.platform, snapshot.price) == ("momox", 4.0)


def test_discard_stale_result(client, monkeypatch):
    login(client)
    state = client.app.state
    with state.SessionLocal() as db:
        db.add(Item(title="Old", rebuy_url=LINK))
        db.commit()

    async def changed(identifier, url, http_client):
        with state.SessionLocal() as db:
            db.get(Item, 1).title = "New"
            db.commit()
        return [PriceOffer(title=url, price=1.0)]

    monkeypatch.setattr(ADAPTERS["rebuy"], "search", changed)
    assert client.post("/api/items/1/prices/check", headers=CSRF).status_code == 409
    assert client.get("/api/items/1/prices").json() == []


def test_manual_due_list(client, monkeypatch):
    login(client)
    state = client.app.state
    now = datetime(2027, 1, 10)
    monkeypatch.setattr(prices, "utcnow", lambda: now)
    monkeypatch.setattr("app.routers.items.utcnow", lambda: now)
    path = "/api/items/prices/due"

    def due():
        return [(row["id"], row["last_price"]) for row in client.get(path).json()]

    with state.SessionLocal() as db:
        for title, status, code in [
            ("Old", "forsale", "9783442479226"),
            ("Fresh", "forsale", "9783442479227"),
            ("New", "forsale", "3-446-23489-6"),
            ("Owned", "owned", "9783442479226"),
            ("No code", "forsale", ""),
        ]:
            db.add(Item(title=title, status=status, identifier=code))
        db.flush()
        for item_id, days, source in [(1, 3, "manual"), (2, 1, "manual"), (3, 1, "legacy")]:
            db.add(
                PriceSnapshot(
                    item_id=item_id,
                    platform="momox",
                    price=item_id,
                    source=source,
                    fetched_at=now - timedelta(days=days),
                )
            )
        db.commit()
    assert due() == [(3, None), (1, 1)]
    body = {"platform": "momox"}
    url = "/api/items/1/prices/not-bought"
    assert client.post(url, json=body, headers=CSRF).status_code == 204
    assert due() == [(3, None)]
    assert len(client.get("/api/items/1/prices").json()) == 1
    now += timedelta(days=3)
    assert due() == [(3, None), (1, 1), (2, 2)]
    with state.SessionLocal() as db:
        set_enabled_platforms(db, ["rebuy"])
        db.commit()
    assert due() == []
