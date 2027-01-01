"""One serialized price worker for the single-process deployment."""

import asyncio
import logging
import re
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .adapters import ADAPTERS, AdapterError
from .database import utcnow
from .models import Item, PriceAttempt, PriceSnapshot, Setting
from .schemas import PriceCheckPlatformResult, PriceCheckResponse, PriceOfferRead, PriceSnapshotRead
from .settings_store import get_check_interval, get_enabled_platforms, paused_until

logger = logging.getLogger(__name__)
TICK_SECONDS = 20 * 60
BARCODE = r"^(?:[0-9]{8}|[0-9]{9}[0-9Xx]|[0-9]{12,13})$"


class ItemChanged(Exception):
    """The item was changed or deleted while a provider was responding."""


def _due(db: Session, now: datetime) -> tuple[Item, list[str]] | None:
    cutoff = now - timedelta(days=get_check_interval(db))
    names = [name for name in get_enabled_platforms(db) if not paused_until(db, name, now)]
    candidates = []
    compact = func.replace(func.replace(Item.identifier, "-", ""), " ", "")
    for name in names:
        stmt = (
            select(Item, PriceAttempt.attempted_at)
            .outerjoin(
                PriceAttempt, (PriceAttempt.item_id == Item.id) & (PriceAttempt.platform == name)
            )
            .where(
                Item.status == "forsale",
                compact.regexp_match(BARCODE),
                or_(PriceAttempt.attempted_at.is_(None), PriceAttempt.attempted_at <= cutoff),
            )
            .order_by(PriceAttempt.attempted_at, Item.id)
            .limit(1)
        )
        row = db.execute(stmt).first()
        if row:
            candidates.append((row.attempted_at or datetime.min, row.Item.id, row.Item))
    if not candidates:
        return None
    item = min(candidates, key=lambda row: row[:2])[2]
    recent = set(
        db.scalars(
            select(PriceAttempt.platform).where(
                PriceAttempt.item_id == item.id, PriceAttempt.attempted_at > cutoff
            )
        )
    )
    return item, [name for name in names if name not in recent]


async def run_due(state) -> None:
    if state.price_lock.locked():
        return
    with state.SessionLocal() as db:
        due = _due(db, utcnow())
        if due:
            item, names = due
            try:
                await check_item(state, db, item, names)
            except ItemChanged:
                logger.info("Discarded scheduled result for a changed item")


async def schedule_prices(state) -> None:
    while True:
        await asyncio.sleep(TICK_SECONDS)
        try:
            await run_due(state)
        except Exception:
            logger.exception("Scheduled price check failed")


async def check_item(state, db: Session, item: Item, names: list[str]) -> PriceCheckResponse:
    query = item.identifier.strip() or f"{item.title} {item.creator}".strip()
    compact = item.identifier.replace("-", "").replace(" ", "")
    if re.fullmatch(BARCODE, compact):
        query = compact.upper()
    results = []
    created = []
    timeout = state.settings.fetch_timeout_seconds
    version = item.updated_at
    async with state.price_lock, state.http_client_factory(timeout) as client:
        for name, adapter in ADAPTERS.items():
            if name not in names:
                results.append(PriceCheckPlatformResult(platform=name, status="disabled"))
                continue
            now = utcnow()
            if paused_until(db, name, now):
                results.append(
                    PriceCheckPlatformResult(
                        platform=name, status="error", error="Platform temporarily paused"
                    )
                )
                continue
            db.merge(PriceAttempt(item_id=item.id, platform=name, attempted_at=now))
            db.commit()  # Release SQLite before network I/O and keep attempts across restarts.
            pause = 60
            reads = []
            try:
                async with asyncio.timeout(timeout):
                    offers = await adapter.search(query, client)
                reads = [PriceOfferRead.model_validate(o, from_attributes=True) for o in offers]
            except Exception as exc:  # noqa: BLE001 - isolate third-party adapter failures
                pause = exc.pause_seconds if isinstance(exc, AdapterError) else 3600
                message = str(exc) if isinstance(exc, AdapterError) else type(exc).__name__
                logger.warning("%s price check failed: %s", name, message)
                results.append(
                    PriceCheckPlatformResult(platform=name, status="error", error=message)
                )
            else:
                results.append(
                    PriceCheckPlatformResult(
                        platform=name, status="ok" if reads else "no_results", offers=reads
                    )
                )
            resume = utcnow() + timedelta(seconds=min(pause, 10**11))
            db.merge(Setting(key=f"price_resume_{name}", value=resume.isoformat()))
            db.flush()  # Hold the SQLite write lock while checking the item version.
            if db.scalar(select(Item.updated_at).where(Item.id == item.id)) != version:
                db.commit()
                raise ItemChanged
            for offer in reads:
                snapshot = PriceSnapshot(
                    item_id=item.id, platform=name, **offer.model_dump(exclude={"title"})
                )
                db.add(snapshot)
                created.append(snapshot)
            db.commit()
    return PriceCheckResponse(
        results=results, snapshots=[PriceSnapshotRead.model_validate(s) for s in created]
    )
