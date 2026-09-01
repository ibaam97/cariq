from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models import Car, MaintenanceSchedule, ScheduleStatus, User
from app.schemas.maintenance import MaintenanceScheduleUpdate
from app.services.maintenance.store import (
    find_due_schedules,
    list_schedules_for_car,
    patch_schedule,
)


async def _create_user(email: str) -> User:
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="GB", password_hash=hash_password("pw"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _create_car(user_id: UUID) -> Car:
    async with AsyncSessionLocal() as session:
        car = Car(
            user_id=user_id,
            make="Ford",
            model="Focus",
            year=2020,
            mileage=45_000,
            fuel_type="petrol",
        )
        session.add(car)
        await session.commit()
        await session.refresh(car)
        return car


async def _create_dateless_schedule(car_id: UUID, schedule_type: str = "insurance") -> UUID:
    async with AsyncSessionLocal() as session:
        schedule = MaintenanceSchedule(
            car_id=car_id,
            type=schedule_type,
            interval_months=12,
            next_due_date=None,
            roll_policy="from_due_date",
            status=ScheduleStatus.needs_date,
        )
        session.add(schedule)
        await session.commit()
        await session.refresh(schedule)
        return schedule.id


async def _cleanup_user(email: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(text("delete from users where email = :email"), {"email": email})
        await session.commit()


@pytest.mark.asyncio
async def test_needs_date_schedule_is_excluded_from_due_scan() -> None:
    email = f"maint-needs-date-scan-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        schedule_id = await _create_dateless_schedule(car.id)

        async with AsyncSessionLocal() as session:
            due = await find_due_schedules(session, today=date(2026, 8, 18))

        assert schedule_id not in {row.id for row in due}
    finally:
        await _cleanup_user(email)


@pytest.mark.asyncio
async def test_setting_a_date_flips_needs_date_to_pending() -> None:
    email = f"maint-needs-date-flip-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        schedule_id = await _create_dateless_schedule(car.id)

        async with AsyncSessionLocal() as session:
            patched = await patch_schedule(
                session,
                str(user.id),
                schedule_id,
                MaintenanceScheduleUpdate(next_due_date=date(2026, 9, 1)),
                today=date(2026, 8, 18),
            )

        assert patched.next_due_date == date(2026, 9, 1)
        assert patched.status == ScheduleStatus.pending

        async with AsyncSessionLocal() as session:
            due = await find_due_schedules(session, today=date(2026, 9, 1))

        assert schedule_id in {row.id for row in due}
    finally:
        await _cleanup_user(email)


@pytest.mark.asyncio
async def test_needs_date_schedule_reads_with_no_due_date() -> None:
    email = f"maint-needs-date-read-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        schedule_id = await _create_dateless_schedule(car.id)

        async with AsyncSessionLocal() as session:
            rows = await list_schedules_for_car(
                session,
                str(user.id),
                car.id,
                today=date(2026, 8, 18),
            )

        row = next(item for item in rows if item.id == schedule_id)
        assert row.next_due_date is None
        assert row.days_until_due is None
        assert row.is_overdue is False
        assert row.status.value == "needs_date"
    finally:
        await _cleanup_user(email)
