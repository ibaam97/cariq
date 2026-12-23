from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models import Car, MaintenanceEvent, User
from app.schemas.maintenance import MaintenanceScheduleCreate
from app.services.maintenance.store import create_schedule_for_car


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
            year=2014,
            mileage=120_000,
            annual_mileage_rate=10_000,
            fuel_type="petrol",
        )
        session.add(car)
        await session.commit()
        await session.refresh(car)
        return car


async def _cleanup_users(*emails: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("delete from users where email = any(:emails)"), {"emails": list(emails)}
        )
        await session.commit()


@pytest.mark.asyncio
async def test_car_maintenance_response_includes_estimated_and_overdue_flags(
    authenticated_client: AsyncClient,
) -> None:
    email = f"maint-read-{uuid4()}@example.com"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="mot",
                    known_next_due_date=date.today().replace(year=date.today().year - 1),
                ),
                today=date.today(),
            )
            estimated = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="oil_change",
                    interval_months=120,
                    interval_miles=1_000,
                    last_completed_at=date.today(),
                    last_completed_mileage=120_000,
                ),
                today=date.today(),
            )

            session.add_all(
                [
                    MaintenanceEvent(
                        schedule_id=estimated.id,
                        completed_at=date(2026, 1, 15),
                        mileage_at_completion=121_000,
                        note="First",
                        cost_pence=12000,
                        currency="GBP",
                    ),
                    MaintenanceEvent(
                        schedule_id=estimated.id,
                        completed_at=date(2026, 4, 1),
                        mileage_at_completion=122_000,
                        note="Second",
                        cost_pence=9000,
                        currency="GBP",
                    ),
                ]
            )
            await session.commit()

        # Use dedicated user token to read this user's car.
        from app.core.security import create_access_token

        authenticated_client.headers["Authorization"] = (
            f"Bearer {create_access_token(str(user.id))}"
        )
        response = await authenticated_client.get(f"/cars/{car.id}/maintenance")

        assert response.status_code == 200
        rows = response.json()
        by_type = {row["type"]: row for row in rows}

        assert by_type["mot"]["is_estimated"] is False
        assert by_type["mot"]["is_overdue"] is True

        assert by_type["oil_change"]["is_estimated"] is True
        assert by_type["oil_change"]["is_overdue"] is False
        assert by_type["oil_change"]["last_completed_at"] == "2026-04-01"
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_maintenance_history_returns_newest_first(
    authenticated_client: AsyncClient,
) -> None:
    email = f"maint-history-{uuid4()}@example.com"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date.today()),
                today=date.today(),
            )
            session.add_all(
                [
                    MaintenanceEvent(
                        schedule_id=schedule.id,
                        completed_at=date(2026, 2, 1),
                        mileage_at_completion=120_500,
                        note="Older",
                        cost_pence=5000,
                        currency="GBP",
                    ),
                    MaintenanceEvent(
                        schedule_id=schedule.id,
                        completed_at=date(2026, 6, 1),
                        mileage_at_completion=123_000,
                        note="Newest",
                        cost_pence=7000,
                        currency="GBP",
                    ),
                ]
            )
            await session.commit()

        from app.core.security import create_access_token

        authenticated_client.headers["Authorization"] = (
            f"Bearer {create_access_token(str(user.id))}"
        )
        response = await authenticated_client.get(f"/maintenance/{schedule.id}/history")

        assert response.status_code == 200
        history = response.json()
        assert [event["completed_at"] for event in history] == ["2026-06-01", "2026-02-01"]
        assert history[0]["mileage_at_completion"] == 123000
        assert history[0]["note"] == "Newest"
        assert history[0]["cost_pence"] == 7000
        assert history[0]["currency"] == "GBP"
    finally:
        await _cleanup_users(email)
