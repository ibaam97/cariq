from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.vehicle_lookup import (
    VehicleLookupIn,
    VehicleLookupResult,
    VehicleLookupUnavailable,
)
from app.services.vehicle_lookup.store import VehicleLookupValidationError, lookup_vehicle

router = APIRouter(tags=["vehicle-lookup"])


@router.post(
    "/vehicle-lookup",
    response_model=VehicleLookupResult | VehicleLookupUnavailable,
)
async def lookup_vehicle_identity(
    payload: VehicleLookupIn,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),  # noqa: B008
) -> VehicleLookupResult | VehicleLookupUnavailable:
    try:
        return await lookup_vehicle(db, user_id, payload.reg)
    except VehicleLookupValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
