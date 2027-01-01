from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from ..database import utcnow
from ..models import Session
from ..prices import scheduled_count
from ..schemas import AppSettingsRead, AppSettingsUpdate
from ..security import get_current_session, get_db
from ..settings_store import (
    get_check_interval,
    get_enabled_platforms,
    paused_until,
    set_check_interval,
    set_enabled_platforms,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=AppSettingsRead)
def read_settings(
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> AppSettingsRead:
    enabled = get_enabled_platforms(db)
    now = utcnow()
    return AppSettingsRead(
        enabled_platforms=enabled,
        price_paused_until={
            name: until for name in enabled if (until := paused_until(db, name, now))
        },
        price_check_interval_days=get_check_interval(db),
        price_check_items=scheduled_count(db),
    )


@router.put("", response_model=AppSettingsRead)
def write_settings(
    payload: AppSettingsUpdate,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> AppSettingsRead:
    set_enabled_platforms(db, list(payload.enabled_platforms))
    set_check_interval(db, payload.price_check_interval_days)
    db.commit()
    return read_settings(db, _session)
