from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy import delete
from sqlalchemy.orm import Session as DbSession

from .adapters import ADAPTERS, DEFAULT_PLATFORMS
from .models import Setting

KEY_ENABLED_PLATFORMS = "enabled_platforms"
KEY_CHECK_INTERVAL_DAYS = "price_check_interval_days"
LEGACY_KEY_CHECK_INTERVAL_MINUTES = "price_check_interval_minutes"
DEFAULT_CHECK_INTERVAL_DAYS = 3


def paused_until(db: DbSession, name: str, now: datetime) -> datetime | None:
    row = db.get(Setting, f"price_resume_{name}")
    if row is None:
        return None
    resume = datetime.fromisoformat(row.value)
    return resume if resume > now else None


def get_enabled_platforms(db: DbSession) -> list[str]:
    raw = db.get(Setting, KEY_ENABLED_PLATFORMS)
    if raw is None:
        return list(DEFAULT_PLATFORMS)
    try:
        platforms = json.loads(raw.value)
    except ValueError:
        return list(DEFAULT_PLATFORMS)
    if not isinstance(platforms, list):
        return list(DEFAULT_PLATFORMS)
    return list(dict.fromkeys(p for p in platforms if isinstance(p, str) and p in ADAPTERS))


def set_enabled_platforms(db: DbSession, platforms: list[str]) -> None:
    value = json.dumps([p for p in platforms if p in ADAPTERS])
    db.merge(Setting(key=KEY_ENABLED_PLATFORMS, value=value))


def get_check_interval(db: DbSession) -> int:
    """Return the price-check interval in days (minimum 1)."""
    raw = db.get(Setting, KEY_CHECK_INTERVAL_DAYS)
    if raw is not None:
        try:
            return min(30, max(1, int(raw.value)))
        except ValueError:
            return DEFAULT_CHECK_INTERVAL_DAYS
    legacy = db.get(Setting, LEGACY_KEY_CHECK_INTERVAL_MINUTES)
    if legacy is not None:
        try:
            minutes = int(legacy.value)
            return min(30, max(1, (minutes + 1439) // 1440))
        except ValueError:
            return DEFAULT_CHECK_INTERVAL_DAYS
    return DEFAULT_CHECK_INTERVAL_DAYS


def set_check_interval(db: DbSession, days: int) -> None:
    db.merge(Setting(key=KEY_CHECK_INTERVAL_DAYS, value=str(max(1, days))))
    db.execute(delete(Setting).where(Setting.key == LEGACY_KEY_CHECK_INTERVAL_MINUTES))
