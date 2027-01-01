"""One serialized price worker for the single-process deployment."""

import asyncio
import logging
import random
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, true
from sqlalchemy.orm import Session

from .adapters import ADAPTERS, AdapterError
from .database import utcnow
from .models import Item, PriceAttempt, PriceSnapshot, Setting
from .schemas import (
    DueItem,
    PriceCheckPlatformResult,
    PriceCheckResponse,
    PriceOfferRead,
    PriceSnapshotRead,
)
from .settings_store import get_check_interval, get_enabled_platforms, paused_until

logger = logging.getLogger(__name__)
TICK_SECONDS = 5 * 60  # Also shown in the UI: PriceLoadWarning.svelte and i18n.ts
JITTER_SECONDS = 60
BARCODE = r"^(?:[0-9]{8}|[0-9]{9}[0-9Xx]|[0-9]{12,13})$"


class ItemChanged(Exception):
    """The item was changed or deleted while a provider was responding."""


def _due(db: Session, now: datetime) -> tuple[Item, list[str]] | None:
    cutoff = now - timedelta(days=get_check_interval(db))
    names = [name for name in get_enabled_platforms(db) if not paused_until(db, name, now)]
    candidates = []
    compact = func.replace(func.replace(Item.identifier, "-", ""), " ", "")
    for name in names:
        link_field = ADAPTERS[name].link_field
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
        if link_field:
            stmt = stmt.where(getattr(Item, link_field) != "")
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


def scheduled_count(db: Session) -> int:
    """Items the scheduler checks on at least one enabled platform."""
    links = [ADAPTERS[name].link_field for name in get_enabled_platforms(db)]
    if not links:
        return 0
    compact = func.replace(func.replace(Item.identifier, "-", ""), " ", "")
    return db.scalar(
        select(func.count(Item.id)).where(
            Item.status == "forsale",
            compact.regexp_match(BARCODE),
            or_(*(getattr(Item, link) != "" if link else true() for link in links)),
        )
    )


def manual_due(db: Session, platform: str, now: datetime) -> list[DueItem]:
    """Items for sale without a check or manual price within the interval."""
    if platform not in get_enabled_platforms(db):
        return []
    cutoff = now - timedelta(days=get_check_interval(db))
    compact = func.replace(func.replace(Item.identifier, "-", ""), " ", "")
    items = db.scalars(
        select(Item)
        .outerjoin(
            PriceAttempt, (PriceAttempt.item_id == Item.id) & (PriceAttempt.platform == platform)
        )
        .where(
            Item.status == "forsale",
            compact.regexp_match(BARCODE),
            or_(PriceAttempt.attempted_at.is_(None), PriceAttempt.attempted_at <= cutoff),
        )
    ).all()
    due = []
    for item in items:
        last = db.scalar(
            select(PriceSnapshot)
            .where(
                PriceSnapshot.item_id == item.id,
                PriceSnapshot.platform == platform,
                PriceSnapshot.source != "legacy",
            )
            .order_by(PriceSnapshot.fetched_at.desc(), PriceSnapshot.id.desc())
            .limit(1)
        )
        if last is None or last.fetched_at <= cutoff:
            due.append(
                DueItem(
                    id=item.id,
                    title=item.title,
                    identifier=item.identifier,
                    last_price=last.price if last else None,
                    last_price_at=last.fetched_at if last else None,
                )
            )
    return sorted(due, key=lambda entry: (entry.last_price_at or datetime.min, entry.id))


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
        await asyncio.sleep(TICK_SECONDS + random.uniform(-JITTER_SECONDS, JITTER_SECONDS))
        try:
            await run_due(state)
        except Exception:
            logger.exception("Scheduled price check failed")


async def check_item(state, db: Session, item: Item, names: list[str]) -> PriceCheckResponse:
    results = []
    created = []
    timeout = state.settings.fetch_timeout_seconds
    version = item.updated_at
    identifier = item.identifier
    async with state.price_lock, state.http_client_factory(timeout) as client:
        for name, adapter in ADAPTERS.items():
            if name not in names:
                results.append(PriceCheckPlatformResult(platform=name, status="disabled"))
                continue
            url = getattr(item, adapter.link_field) if adapter.link_field else ""
            if adapter.link_field and not url:
                results.append(PriceCheckPlatformResult(platform=name, status="no_link"))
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
                    offers = await adapter.search(identifier, url, client)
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
