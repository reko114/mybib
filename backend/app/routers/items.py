from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DbSession

from ..adapters import ADAPTERS
from ..config import Settings
from ..covers import (
    CoverTooLargeError,
    UnsupportedCoverError,
    content_type_for,
    covers_dir,
    delete_cover_file,
    read_valid_cover,
)
from ..csv_import import parse_csv_import
from ..database import utcnow
from ..models import Item, PriceSnapshot, Session
from ..schemas import (
    CsvImportError,
    CsvImportResult,
    ItemCreate,
    ItemRead,
    ItemUpdate,
    PriceCheckPlatformResult,
    PriceCheckResponse,
    PriceOfferRead,
    PriceSnapshotRead,
    SuggestionsResponse,
)
from ..security import get_current_session, get_db
from ..settings_store import get_enabled_platforms

router = APIRouter(prefix="/items", tags=["items"])

MAX_CSV_BYTES = 5 * 1024 * 1024


def _get_item(db: DbSession, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Item not found")
    return item


ARCHIVED_STATUSES = ("sold", "disposed")


@router.get("", response_model=list[ItemRead])
def list_items(
    q: str = Query(default="", max_length=200),
    status_filter: str | None = Query(default=None, alias="status"),
    media_type: str | None = Query(default=None),
    include_archived: bool = Query(default=False),
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> list[Item]:
    stmt = select(Item)
    if q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Item.title.ilike(pattern),
                Item.creator.ilike(pattern),
                Item.publisher.ilike(pattern),
                Item.identifier.ilike(pattern),
                Item.tags.ilike(pattern),
                Item.source.ilike(pattern),
                Item.owner.ilike(pattern),
            )
        )
    if status_filter:
        stmt = stmt.where(Item.status == status_filter)
    elif not include_archived:
        # Default filter: hide sold and disposed items unless the user
        # explicitly asks for them or filters by one of those statuses.
        stmt = stmt.where(Item.status.notin_(ARCHIVED_STATUSES))
    if media_type:
        stmt = stmt.where(Item.media_type == media_type)
    stmt = stmt.order_by(Item.created_at.desc(), Item.id.desc())
    return list(db.scalars(stmt).all())


@router.get("/suggestions", response_model=SuggestionsResponse)
def field_suggestions(
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> SuggestionsResponse:
    def distinct_values(column) -> list[str]:  # type: ignore[no-untyped-def]
        rows = db.scalars(select(column).where(column != "").distinct().order_by(column)).all()
        return [value for value in rows if value]

    return SuggestionsResponse(
        source=distinct_values(Item.source),
        owner=distinct_values(Item.owner),
    )


@router.post("", response_model=ItemRead, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Item:
    item = Item(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.post("/import/csv", response_model=CsvImportResult)
async def import_csv(
    file: UploadFile = File(...),
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> CsvImportResult:
    data = await file.read(MAX_CSV_BYTES + 1)
    if len(data) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV file too large (max 5 MB)")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV must be UTF-8 encoded") from exc
    try:
        payloads, errors = parse_csv_import(text)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    created = 0
    for payload in payloads:
        db.add(Item(**payload.model_dump()))
        created += 1
    if created:
        db.commit()
    return CsvImportResult(
        imported=created,
        failed=len(errors),
        errors=[CsvImportError(**error) for error in errors],
    )


@router.get("/{item_id}", response_model=ItemRead)
def get_item(
    item_id: int,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Item:
    return _get_item(db, item_id)


@router.put("/{item_id}", response_model=ItemRead)
def update_item(
    item_id: int,
    payload: ItemUpdate,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Item:
    item = _get_item(db, item_id)
    for field, value in payload.model_dump().items():
        setattr(item, field, value)
    item.updated_at = utcnow()
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: int,
    request: Request,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Response:
    item = _get_item(db, item_id)
    cover_filename = item.cover_filename
    db.delete(item)
    db.commit()
    delete_cover_file(request.app.state.settings, cover_filename)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{item_id}/cover", response_model=ItemRead)
async def upload_cover(
    item_id: int,
    request: Request,
    file: UploadFile = File(...),
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Item:
    item = _get_item(db, item_id)
    try:
        data, extension = await read_valid_cover(file)
    except CoverTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except UnsupportedCoverError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc

    settings: Settings = request.app.state.settings
    directory = covers_dir(settings)
    filename = f"{item.id}-{uuid4().hex}{extension}"
    (directory / filename).write_bytes(data)

    old_filename = item.cover_filename
    item.cover_filename = filename
    item.updated_at = utcnow()
    db.commit()
    db.refresh(item)
    delete_cover_file(settings, old_filename)
    return item


@router.delete("/{item_id}/cover", response_model=ItemRead)
def remove_cover(
    item_id: int,
    request: Request,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> Item:
    item = _get_item(db, item_id)
    old_filename = item.cover_filename
    if old_filename:
        item.cover_filename = None
        item.updated_at = utcnow()
        db.commit()
        db.refresh(item)
        delete_cover_file(request.app.state.settings, old_filename)
    return item


@router.get("/{item_id}/cover")
def get_cover(
    item_id: int,
    request: Request,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> FileResponse:
    item = _get_item(db, item_id)
    if not item.cover_filename:
        raise HTTPException(status_code=404, detail="No cover")
    path = covers_dir(request.app.state.settings) / Path(item.cover_filename).name
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No cover")
    return FileResponse(
        path,
        media_type=content_type_for(item.cover_filename),
        headers={"Cache-Control": "private, max-age=3600"},
    )


@router.get("/{item_id}/prices", response_model=list[PriceSnapshotRead])
def list_prices(
    item_id: int,
    limit: int = Query(default=200, ge=1, le=1000),
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> list[PriceSnapshot]:
    _get_item(db, item_id)
    stmt = (
        select(PriceSnapshot)
        .where(PriceSnapshot.item_id == item_id)
        .order_by(PriceSnapshot.fetched_at.desc(), PriceSnapshot.id.desc())
        .limit(limit)
    )
    return list(db.scalars(stmt).all())


@router.post("/{item_id}/prices/check", response_model=PriceCheckResponse)
async def check_prices(
    item_id: int,
    request: Request,
    db: DbSession = Depends(get_db),
    _session: Session = Depends(get_current_session),
) -> PriceCheckResponse:
    settings: Settings = request.app.state.settings
    item = _get_item(db, item_id)
    query = item.identifier.strip() or item.title.strip()
    if item.creator.strip() and not item.identifier.strip():
        query = f"{item.title} {item.creator}".strip()
    if not query:
        raise HTTPException(status_code=400, detail="Item has no identifier or title")

    enabled = set(get_enabled_platforms(db))
    results: list[PriceCheckPlatformResult] = []
    created: list[PriceSnapshot] = []
    client = request.app.state.http_client_factory(settings.fetch_timeout_seconds)
    try:
        for name, adapter in ADAPTERS.items():
            if name not in enabled:
                results.append(PriceCheckPlatformResult(platform=name, status="disabled"))
                continue
            try:
                offers = await adapter.search(query, client)
            except Exception as exc:  # noqa: BLE001 - adapters fail soft by design
                results.append(
                    PriceCheckPlatformResult(platform=name, status="error", error=str(exc))
                )
                continue

            offer_reads: list[PriceOfferRead] = []
            fetched_at = utcnow()
            for offer in offers:
                offer_reads.append(
                    PriceOfferRead(
                        title=offer.title,
                        price=offer.price,
                        currency=offer.currency,
                        condition=offer.condition,
                        url=offer.url,
                        available=offer.available,
                    )
                )
                snapshot = PriceSnapshot(
                    item_id=item.id,
                    platform=name,
                    price=offer.price,
                    currency=offer.currency,
                    condition=offer.condition,
                    url=offer.url,
                    available=offer.available,
                    fetched_at=fetched_at,
                )
                db.add(snapshot)
                created.append(snapshot)
            results.append(
                PriceCheckPlatformResult(
                    platform=name,
                    status="ok" if offers else "no_results",
                    offers=offer_reads,
                )
            )
        if created:
            db.commit()
            for snapshot in created:
                db.refresh(snapshot)
    finally:
        await client.aclose()

    return PriceCheckResponse(
        results=results,
        snapshots=[PriceSnapshotRead.model_validate(s) for s in created],
    )
