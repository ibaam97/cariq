"""Car service layer. Every query must be scoped by user_id to enforce ownership."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Car
from app.schemas.cars import CarCreate, CarUpdate


async def get_car_for_user(session: AsyncSession, car_id: UUID, user_id: str) -> Car | None:
    stmt = select(Car).where(Car.id == car_id, Car.user_id == user_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def list_cars_for_user(session: AsyncSession, user_id: str) -> list[Car]:
    stmt = select(Car).where(Car.user_id == user_id).order_by(Car.created_at.desc())
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def create_car(session: AsyncSession, user_id: str, data: CarCreate) -> Car:
    car = Car(user_id=user_id, **data.model_dump())
    session.add(car)
    await session.commit()
    await session.refresh(car)
    return car


async def update_car(
    session: AsyncSession,
    car_id: UUID,
    user_id: str,
    data: CarUpdate,
) -> Car | None:
    car = await get_car_for_user(session, car_id, user_id)
    if car is None:
        return None

    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(car, key, value)

    await session.commit()
    await session.refresh(car)
    return car


async def delete_car(session: AsyncSession, car_id: UUID, user_id: str) -> bool:
    car = await get_car_for_user(session, car_id, user_id)
    if car is None:
        return False

    await session.delete(car)
    await session.commit()
    return True