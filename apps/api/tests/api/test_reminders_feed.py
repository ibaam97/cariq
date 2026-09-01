from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import date
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.security import create_access_token, hash_password
from app.db.session import AsyncSessionLocal
from app.main import app
from app.models import Car, ReminderNotification, User
from app.schemas.maintenance import MaintenanceScheduleCreate
from app.services.maintenance.notifications import create_reminder_notification
from app.services.maintenance.store import create_schedule_for_car


@pytest.fixture
async def reminder_clients() -> AsyncIterator[tuple[AsyncClient, AsyncClient, User, User]]:
    email_a = f"reminders-a-{uuid4()}@example.com"
    email_b = f"reminders-b-{uuid4()}@example.com"

    async with AsyncSessionLocal() as session:
        user_a = User(email=email_a, country="GB", password_hash=hash_password("pw"))
        user_b = User(email=email_b, country="GB", password_hash=hash_password("pw"))
        session.add_all([user_a, user_b])
        await session.commit()
        await session.refresh(user_a)
        await session.refresh(user_b)

    client_a = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {create_access_token(str(user_a.id))}"},
    )
    client_b = AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        headers={"Authorization": f"Bearer {create_access_token(str(user_b.id))}"},
    )

    async with client_a, client_b:
        yield client_a, client_b, user_a, user_b

    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.in_([email_a, email_b])))
        await session.commit()


async def _create_car(user_id: UUID, *, make: str = "Ford", model: str = "Focus") -> Car:
    async with AsyncSessionLocal() as session:
        car = Car(
            user_id=user_id,
            make=make,
            model=model,
            year=2014,
            mileage=125_000,
            annual_mileage_rate=10_000,
            fuel_type="petrol",
        )
        session.add(car)
        await session.commit()
        await session.refresh(car)
        return car


@pytest.mark.asyncio
async def test_get_reminders_is_ownership_scoped_with_unread_count(
    reminder_clients: tuple[AsyncClient, AsyncClient, User, User],
) -> None:
    client_a, client_b, user_a, _ = reminder_clients
    car = await _create_car(user_a.id)

    async with AsyncSessionLocal() as session:
        due_schedule = await create_schedule_for_car(
            session,
            str(user_a.id),
            car.id,
            MaintenanceScheduleCreate(type="mot", known_next_due_date=date.today()),
            today=date.today(),
        )
        overdue_schedule = await create_schedule_for_car(
            session,
            str(user_a.id),
            car.id,
            MaintenanceScheduleCreate(type="insurance", known_next_due_date=date(2026, 1, 1)),
            today=date.today(),
        )

        due_notification = await create_reminder_notification(
            session,
            due_schedule,
            today=date.today(),
        )
        overdue_notification = await create_reminder_notification(
            session,
            overdue_schedule,
            today=date.today(),
        )
        overdue_notification.read_at = due_notification.created_at
        await session.commit()

    response_a = await client_a.get("/reminders")
    response_b = await client_b.get("/reminders")

    assert response_a.status_code == 200
    assert response_a.json()["unread_count"] == 1
    assert len(response_a.json()["items"]) == 2
    assert response_a.json()["items"][0]["car_label"] == "2014 Ford Focus"

    assert response_b.status_code == 200
    assert response_b.json()["unread_count"] == 0
    assert response_b.json()["items"] == []


@pytest.mark.asyncio
async def test_mark_read_is_idempotent(
    reminder_clients: tuple[AsyncClient, AsyncClient, User, User],
) -> None:
    client_a, _, user_a, _ = reminder_clients
    car = await _create_car(user_a.id, make="Toyota", model="Yaris")

    async with AsyncSessionLocal() as session:
        schedule = await create_schedule_for_car(
            session,
            str(user_a.id),
            car.id,
            MaintenanceScheduleCreate(type="mot", known_next_due_date=date.today()),
            today=date.today(),
        )
        notification = await create_reminder_notification(session, schedule, today=date.today())
        await session.commit()
        reminder_id = notification.id

    first = await client_a.post(f"/reminders/{reminder_id}/read")
    second = await client_a.post(f"/reminders/{reminder_id}/read")
    feed = await client_a.get("/reminders")

    assert first.status_code == 200
    assert second.status_code == 200
    assert feed.status_code == 200
    assert feed.json()["unread_count"] == 0

    async with AsyncSessionLocal() as session:
        stored = await session.get(ReminderNotification, reminder_id)
        assert stored is not None
        assert stored.read_at is not None
