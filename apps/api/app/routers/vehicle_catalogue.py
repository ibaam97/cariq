"""Public read-only endpoints over the seeded vehicle make/model catalogue.

Requires an authenticated user even though the data is not sensitive — keeps
the endpoint off the public internet for unauthenticated callers.
"""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.vehicle_catalogue import VehicleModelDetails
from app.services.vehicle_catalogue import (
    get_model_details,
    list_makes,
    list_models_for_make,
)

router = APIRouter(prefix="/vehicle-catalogue", tags=["vehicle-catalogue"])

_CACHE_CONTROL = "public, max-age=86400"


def _compute_etag(payload: Any) -> str:
    canonical = json.dumps(payload, separators=(",", ":"), ensure_ascii=False, sort_keys=True)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    return f'"{digest[:32]}"'


def _cached_json_response(
    payload: Any,
    if_none_match: str | None,
) -> Response:
    etag = _compute_etag(payload)
    headers = {"Cache-Control": _CACHE_CONTROL, "ETag": etag}
    if if_none_match is not None and if_none_match == etag:
        return Response(status_code=status.HTTP_304_NOT_MODIFIED, headers=headers)
    body = json.dumps(payload, ensure_ascii=False)
    return Response(content=body, media_type="application/json", headers=headers)


@router.get("/makes")
async def get_makes(
    user_id: Annotated[str, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
) -> Response:
    makes = await list_makes(db)
    return _cached_json_response(makes, if_none_match)


@router.get("/makes/{make}/models")
async def get_models_for_make(
    make: str,
    user_id: Annotated[str, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
) -> Response:
    models = await list_models_for_make(db, make)
    return _cached_json_response(models, if_none_match)


@router.get("/makes/{make}/models/{model}")
async def get_model_details_endpoint(
    make: str,
    model: str,
    user_id: Annotated[str, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    if_none_match: Annotated[str | None, Header(alias="If-None-Match")] = None,
) -> Response:
    entry = await get_model_details(db, make, model)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found")
    payload = VehicleModelDetails.model_validate(entry).model_dump()
    return _cached_json_response(payload, if_none_match)
