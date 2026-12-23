from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_car_or_404, get_current_user
from app.db.session import get_db
from app.models import Car
from app.schemas.cars import CarCreate, CarRead, CarUpdate
from app.schemas.maintenance import (
	MaintenanceBulkCreateIn,
	MaintenanceBulkCreateOut,
	MaintenanceScheduleCreate,
	MaintenanceScheduleRead,
)
from app.services.cars import create_car, delete_car, list_cars_for_user, update_car
from app.services.maintenance.store import (
	MaintenanceConflictError,
	MaintenanceNotFoundError,
	MaintenanceValidationError,
	bulk_create_schedules_for_car,
	create_schedule_for_car,
	list_schedules_for_car,
	to_schedule_read,
)

router = APIRouter(prefix="/cars", tags=["cars"])


@router.get("", response_model=list[CarRead])
async def list_my_cars(
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> list[CarRead]:
	cars = await list_cars_for_user(db, user_id)
	return [CarRead.model_validate(car) for car in cars]


@router.post("", response_model=CarRead, status_code=status.HTTP_201_CREATED)
async def add_car(
	payload: CarCreate,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> CarRead:
	car = await create_car(db, user_id, payload)
	return CarRead.model_validate(car)


@router.get("/{car_id}", response_model=CarRead)
async def get_car(car: Car = Depends(get_car_or_404)) -> CarRead:
	return CarRead.model_validate(car)


@router.patch("/{car_id}", response_model=CarRead)
async def patch_car(
	car_id: UUID,
	payload: CarUpdate,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> CarRead:
	car = await update_car(db, car_id, user_id, payload)
	if car is None:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car not found")
	return CarRead.model_validate(car)


@router.delete("/{car_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_car(
	car_id: UUID,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> Response:
	deleted = await delete_car(db, car_id, user_id)
	if not deleted:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Car not found")
	return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{car_id}/maintenance", response_model=list[MaintenanceScheduleRead])
async def list_car_maintenance(
	car_id: UUID,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> list[MaintenanceScheduleRead]:
	try:
		return await list_schedules_for_car(db, user_id, car_id, today=date.today())
	except MaintenanceNotFoundError as exc:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
	"/{car_id}/maintenance",
	response_model=MaintenanceScheduleRead,
	status_code=status.HTTP_201_CREATED,
)
async def create_car_maintenance(
	car_id: UUID,
	payload: MaintenanceScheduleCreate,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> MaintenanceScheduleRead:
	try:
		schedule = await create_schedule_for_car(db, user_id, car_id, payload, today=date.today())
		rows = await list_schedules_for_car(db, user_id, car_id, today=date.today())
		for row in rows:
			if row.id == schedule.id:
				return row
		raise HTTPException(
			status_code=status.HTTP_404_NOT_FOUND, detail="Maintenance schedule not found"
		)
	except MaintenanceNotFoundError as exc:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
	except MaintenanceConflictError as exc:
		raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
	except MaintenanceValidationError as exc:
		raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post(
	"/{car_id}/maintenance/bulk",
	response_model=MaintenanceBulkCreateOut,
	status_code=status.HTTP_201_CREATED,
)
async def bulk_create_car_maintenance(
	car_id: UUID,
	payload: MaintenanceBulkCreateIn,
	user_id: str = Depends(get_current_user),
	db: AsyncSession = Depends(get_db),
) -> MaintenanceBulkCreateOut:
	today = date.today()
	try:
		created, skipped = await bulk_create_schedules_for_car(
			db,
			user_id,
			car_id,
			payload.schedules,
			today=today,
		)
	except MaintenanceNotFoundError as exc:
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
	except MaintenanceValidationError as exc:
		raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

	return MaintenanceBulkCreateOut(
		created=[
			to_schedule_read(schedule, today=today, last_completed_at=schedule.seeded_completed_at)
			for schedule in created
		],
		skipped=skipped,
	)
