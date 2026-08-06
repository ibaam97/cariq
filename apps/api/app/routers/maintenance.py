from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.maintenance import MaintenancePresetOut
from app.services.maintenance.store import MaintenanceNotFoundError, get_presets_for_user
from app.services.user_context import UnsupportedCountryError

router = APIRouter(prefix="/maintenance", tags=["maintenance"])


@router.get("/presets", response_model=list[MaintenancePresetOut])
async def list_maintenance_presets(
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenancePresetOut]:
    try:
        return await get_presets_for_user(db, user_id)
    except UnsupportedCountryError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except MaintenanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc