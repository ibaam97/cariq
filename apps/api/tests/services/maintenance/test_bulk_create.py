from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models import Car, MaintenanceSchedule, ScheduleStatus, User
from app.schemas.maintenance import MaintenanceScheduleCreate
from app.services.maintenance.store import (
    MaintenanceNotFoundError,
    MaintenanceValidationError,
    bulk_create_schedules_for_car,
    create_schedule_for_car,
)

TODAY = date(2026, 8, 18)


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


async def _schedules_for_car(car_id: UUID) -> list[MaintenanceSchedule]:
    async with AsyncSessionLocal() as session:
        stmt = select(MaintenanceSchedule).where(MaintenanceSchedule.car_id == car_id)
        return list((await session.execute(stmt)).scalars().all())


async def _cleanup_users(*emails: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("delete from users where email = any(:emails)"), {"emails": list(emails)}
        )
        await session.commit()


@pytest.mark.asyncio
async def test_bulk_create_handles_mixed_date_sources() -> None:
    email = f"bulk-mixed-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            created, skipped = await bulk_create_schedules_for_car(
                session,
                str(user.id),
                car.id,
                [
                    MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 8, 14)),
                    MaintenanceScheduleCreate(
                        type="oil_change",
                        last_completed_at=date(2026, 1, 1),
                        last_completed_mileage=98_000,
                    ),
                    MaintenanceScheduleCreate(type="insurance"),
                ],
                today=TODAY,
            )

        assert skipped == []
        by_type = {schedule.type: schedule for schedule in created}

        assert by_type["mot"].next_due_date == date(2026, 8, 14)
        assert by_type["mot"].due_date_overridden is True
        assert by_type["mot"].status == ScheduleStatus.pending

        assert by_type["oil_change"].next_due_date == date(2027, 1, 1)
        assert by_type["oil_change"].due_date_overridden is False
        assert by_type["oil_change"].status == ScheduleStatus.pending

        assert by_type["insurance"].next_due_date is None
        assert by_type["insurance"].status == ScheduleStatus.needs_date
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_bulk_create_skips_types_already_tracked() -> None:
    email = f"bulk-skip-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 12, 1)),
                today=TODAY,
            )

        async with AsyncSessionLocal() as session:
            created, skipped = await bulk_create_schedules_for_car(
                session,
                str(user.id),
                car.id,
                [
                    MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2027, 1, 1)),
                    MaintenanceScheduleCreate(type="insurance"),
                ],
                today=TODAY,
            )

        assert skipped == ["mot"]
        assert [schedule.type for schedule in created] == ["insurance"]

        mot_rows = [row for row in await _schedules_for_car(car.id) if row.type == "mot"]
        assert len(mot_rows) == 1
        assert mot_rows[0].next_due_date == date(2026, 12, 1)
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_bulk_create_skips_duplicate_types_within_the_payload() -> None:
    email = f"bulk-dupe-payload-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            created, skipped = await bulk_create_schedules_for_car(
                session,
                str(user.id),
                car.id,
                [
                    MaintenanceScheduleCreate(type="insurance"),
                    MaintenanceScheduleCreate(type="insurance"),
                ],
                today=TODAY,
            )

        assert skipped == ["insurance"]
        assert len(created) == 1
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_bulk_create_is_atomic_when_one_item_is_invalid() -> None:
    email = f"bulk-atomic-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            with pytest.raises(MaintenanceValidationError):
                await bulk_create_schedules_for_car(
                    session,
                    str(user.id),
                    car.id,
                    [
                        MaintenanceScheduleCreate(
                            type="mot", known_next_due_date=date(2026, 8, 14)
                        ),
                        MaintenanceScheduleCreate(type="not_a_real_preset"),
                    ],
                    today=TODAY,
                )

        assert await _schedules_for_car(car.id) == []
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_bulk_create_on_another_users_car_is_not_found() -> None:
    email_a = f"bulk-own-a-{uuid4()}@test.local"
    email_b = f"bulk-own-b-{uuid4()}@test.local"
    user_a = await _create_user(email_a)
    user_b = await _create_user(email_b)
    car = await _create_car(user_a.id)

    try:
        async with AsyncSessionLocal() as session:
            with pytest.raises(MaintenanceNotFoundError):
                await bulk_create_schedules_for_car(
                    session,
                    str(user_b.id),
                    car.id,
                    [MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 8, 14))],
                    today=TODAY,
                )

        assert await _schedules_for_car(car.id) == []
    finally:
        await _cleanup_users(email_a, email_b)
