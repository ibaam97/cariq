from __future__ import annotations

from uuid import UUID

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.session import get_db
from app.schemas.maintenance import (
    MaintenanceCompleteIn,
    MaintenanceEventRead,
    MaintenancePresetOut,
    MaintenanceScheduleRead,
    MaintenanceScheduleUpdate,
)
from app.services.maintenance.store import (
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    MaintenanceValidationError,
    complete_schedule,
    delete_schedule,
    get_presets_for_user,
    list_schedule_history,
    patch_schedule,
    to_schedule_read,
)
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


@router.get("/{schedule_id}/history", response_model=list[MaintenanceEventRead])
async def get_maintenance_history(
    schedule_id: UUID,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[MaintenanceEventRead]:
    try:
        return await list_schedule_history(db, user_id, schedule_id)
    except MaintenanceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.patch("/{schedule_id}", response_model=MaintenanceScheduleRead)
async def update_maintenance_schedule(
    schedule_id: UUID,
    payload: MaintenanceScheduleUpdate,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceScheduleRead:
    try:
        schedule = await patch_schedule(db, user_id, schedule_id, payload, today=date.today())
        rows = await list_schedule_history(db, user_id, schedule_id)
        last_completed_at = rows[0].completed_at if rows else None
        return to_schedule_read(
            schedule,
            today=date.today(),
            last_completed_at=last_completed_at,
        )
    except MaintenanceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MaintenanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.delete("/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_maintenance_schedule(
    schedule_id: UUID,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    try:
        await delete_schedule(db, user_id, schedule_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except MaintenanceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{schedule_id}/complete", response_model=MaintenanceScheduleRead)
async def complete_maintenance_schedule(
    schedule_id: UUID,
    payload: MaintenanceCompleteIn,
    user_id: str = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> MaintenanceScheduleRead:
    try:
        return await complete_schedule(db, user_id, schedule_id, payload, today=date.today())
    except MaintenanceNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MaintenanceConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except MaintenanceValidationError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc