from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from ..metadata import MetadataUnavailable, lookup_isbn, normalize_isbn
from ..models import Session
from ..schemas import IsbnLookupResponse
from ..security import get_current_session

router = APIRouter(prefix="/metadata", tags=["metadata"])


@router.get("/isbn/{isbn}", response_model=IsbnLookupResponse)
async def lookup_isbn_endpoint(
    isbn: str,
    request: Request,
    _session: Session = Depends(get_current_session),
) -> IsbnLookupResponse:
    try:
        isbn13 = normalize_isbn(isbn)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid ISBN/EAN/UPC") from exc

    timeout = min(request.app.state.settings.fetch_timeout_seconds, 8.0)
    client = request.app.state.http_client_factory(timeout)
    try:
        result = await lookup_isbn(isbn13, client)
    except MetadataUnavailable as exc:
        raise HTTPException(status_code=503, detail="Metadata providers unavailable") from exc
    finally:
        await client.aclose()

    if result is None:
        raise HTTPException(status_code=404, detail="No metadata found")
    return IsbnLookupResponse(
        identifier=result.identifier,
        media_type=result.media_type,
        title=result.title[:500],
        creator=result.creator[:300],
        publisher=result.publisher[:300],
        year=result.year,
        source=result.source,
    )
