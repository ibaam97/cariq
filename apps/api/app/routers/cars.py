from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_car_or_404, get_current_user
from app.db.session import get_db
from app.models import Car
from app.schemas.cars import CarCreate, CarRead, CarUpdate
from app.services.cars import create_car, delete_car, list_cars_for_user, update_car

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
