from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.jobs.reminders import notify_reminder, scan_due_reminders
from app.models import Car, ReminderNotification, User
from app.schemas.maintenance import MaintenanceScheduleCreate
from app.services.maintenance.store import create_schedule_for_car, get_schedule
from app.worker import WorkerSettings


class _FakeRedis:
    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, object]]] = []

    async def enqueue_job(self, name: str, **kwargs: object) -> None:
        self.calls.append((name, kwargs))


class _FixedDate(date):
    @classmethod
    def today(cls) -> date:
        return cls(2026, 8, 7)


async def _create_user(email: str, *, country: str = "GB") -> User:
    async with AsyncSessionLocal() as session:
        user = User(email=email, country=country, password_hash=hash_password("pw"))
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
            annual_mileage_rate=12_000,
            fuel_type="petrol",
        )
        session.add(car)
        await session.commit()
        await session.refresh(car)
        return car


async def _create_schedule_for(
    user_id: UUID,
    car_id: UUID,
    *,
    schedule_type: str,
    known_next_due_date: date,
):
    async with AsyncSessionLocal() as session:
        return await create_schedule_for_car(
            session,
            str(user_id),
            car_id,
            MaintenanceScheduleCreate(type=schedule_type, known_next_due_date=known_next_due_date),
            today=date(2026, 8, 7),
        )


async def _count_notifications(*, schedule_id: UUID | None = None) -> int:
    async with AsyncSessionLocal() as session:
        stmt = select(func.count()).select_from(ReminderNotification)
        if schedule_id is not None:
            stmt = stmt.where(ReminderNotification.schedule_id == schedule_id)
        return int((await session.execute(stmt)).scalar_one())


async def _cleanup_users(*emails: str) -> None:
    if not emails:
        return
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("delete from users where email = any(:emails)"), {"emails": list(emails)}
        )
        await session.commit()


@pytest.mark.asyncio
async def test_notify_reminder_is_idempotent_for_same_day(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    email = f"job-idem-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        schedule = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="mot",
            known_next_due_date=date(2026, 8, 7),
        )
        ctx = {"sessionmaker": AsyncSessionLocal}

        first = await notify_reminder(ctx, schedule_id=schedule.id)
        second = await notify_reminder(ctx, schedule_id=schedule.id)

        assert first == {"notified": str(schedule.id)}
        assert second == {"skipped": "throttled"}
        assert await _count_notifications(schedule_id=schedule.id) == 1

        async with AsyncSessionLocal() as session:
            refreshed = await get_schedule(session, schedule.id)
            assert refreshed is not None
            assert refreshed.last_notified_at == date(2026, 8, 7)
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_notify_reminder_rolls_back_if_guard_update_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    email = f"job-txn-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        schedule = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="insurance",
            known_next_due_date=date(2026, 8, 7),
        )

        def _raise_update_failure(*_: object, **__: object) -> None:
            raise RuntimeError("forced guard update failure")

        monkeypatch.setattr("app.jobs.reminders._set_last_notified_at", _raise_update_failure)

        with pytest.raises(RuntimeError, match="forced guard update failure"):
            await notify_reminder({"sessionmaker": AsyncSessionLocal}, schedule_id=schedule.id)

        assert await _count_notifications(schedule_id=schedule.id) == 0
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_notify_reminder_throttle_window_behaviour(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    email = f"job-throttle-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        recent = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="mot",
            known_next_due_date=date(2026, 8, 1),
        )
        elapsed = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="insurance",
            known_next_due_date=date(2026, 8, 1),
        )

        async with AsyncSessionLocal() as session:
            recent_row = await get_schedule(session, recent.id)
            elapsed_row = await get_schedule(session, elapsed.id)
            assert recent_row is not None
            assert elapsed_row is not None
            recent_row.last_notified_at = date(2026, 8, 4)
            elapsed_row.last_notified_at = date(2026, 7, 30)
            await session.commit()

        ctx = {"sessionmaker": AsyncSessionLocal}
        recent_result = await notify_reminder(ctx, schedule_id=recent.id)
        elapsed_result = await notify_reminder(ctx, schedule_id=elapsed.id)

        assert recent_result == {"skipped": "throttled"}
        assert elapsed_result == {"notified": str(elapsed.id)}
        assert await _count_notifications(schedule_id=recent.id) == 0
        assert await _count_notifications(schedule_id=elapsed.id) == 1
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_notify_reminder_returns_skip_for_missing_schedule(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    missing = UUID("11111111-1111-1111-1111-111111111111")
    result = await notify_reminder({"sessionmaker": AsyncSessionLocal}, schedule_id=missing)
    assert result == {"skipped": "gone"}


@pytest.mark.asyncio
async def test_notify_reminder_persists_due_and_overdue_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    email = f"job-kind-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        due_today = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="mot",
            known_next_due_date=date(2026, 8, 7),
        )
        overdue = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="insurance",
            known_next_due_date=date(2026, 8, 6),
        )

        ctx = {"sessionmaker": AsyncSessionLocal}
        await notify_reminder(ctx, schedule_id=due_today.id)
        await notify_reminder(ctx, schedule_id=overdue.id)

        async with AsyncSessionLocal() as session:
            rows = list(
                (
                    await session.execute(
                        select(ReminderNotification.schedule_id, ReminderNotification.kind).where(
                            ReminderNotification.schedule_id.in_([due_today.id, overdue.id])
                        )
                    )
                ).all()
            )

        by_id = {schedule_id: kind for schedule_id, kind in rows}
        assert by_id[due_today.id] == "due"
        assert by_id[overdue.id] == "overdue"
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_scan_due_reminders_enqueues_due_only_and_creates_no_notifications(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    email = f"job-scan-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        due_one = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="mot",
            known_next_due_date=date(2026, 8, 7),
        )
        due_two = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="insurance",
            known_next_due_date=date(2026, 8, 6),
        )
        _future = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="oil_change",
            known_next_due_date=date(2026, 8, 12),
        )

        before = await _count_notifications()
        fake_redis = _FakeRedis()
        result = await scan_due_reminders({"sessionmaker": AsyncSessionLocal, "redis": fake_redis})
        after = await _count_notifications()

        assert result == {"enqueued": 2}
        assert after == before
        assert all(name == "notify_reminder" for name, _ in fake_redis.calls)
        enqueued_ids = {call_kwargs["schedule_id"] for _, call_kwargs in fake_redis.calls}
        assert enqueued_ids == {due_one.id, due_two.id}
    finally:
        await _cleanup_users(email)


def test_worker_settings_include_notify_function_and_scan_cron() -> None:
    from app.jobs.reminders import notify_reminder as notify_fn
    from app.jobs.reminders import scan_due_reminders as scan_fn

    assert notify_fn in WorkerSettings.functions
    assert any(getattr(job, "coroutine", None) is scan_fn for job in WorkerSettings.cron_jobs)
    assert any(
        getattr(job, "hour", None) == 8 and getattr(job, "minute", None) == 0
        for job in WorkerSettings.cron_jobs
    )


@pytest.mark.asyncio
async def test_manual_scan_and_redelivery_behaviour_locally(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Local-style smoke: scan enqueues, first notify writes, second notify is idempotent."""
    monkeypatch.setattr("app.jobs.reminders.date", _FixedDate)

    email = f"job-manual-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        due = await _create_schedule_for(
            user.id,
            car.id,
            schedule_type="mot",
            known_next_due_date=date(2026, 8, 7),
        )

        fake_redis = _FakeRedis()
        scan_result = await scan_due_reminders(
            {"sessionmaker": AsyncSessionLocal, "redis": fake_redis}
        )
        assert scan_result == {"enqueued": 1}

        first = await notify_reminder({"sessionmaker": AsyncSessionLocal}, schedule_id=due.id)
        second = await notify_reminder({"sessionmaker": AsyncSessionLocal}, schedule_id=due.id)

        assert first == {"notified": str(due.id)}
        assert second == {"skipped": "throttled"}
        assert await _count_notifications(schedule_id=due.id) == 1

        async with AsyncSessionLocal() as session:
            refreshed = await get_schedule(session, due.id)
            assert refreshed is not None
            assert refreshed.last_notified_at == date(2026, 8, 7)
            assert refreshed.updated_at <= datetime.now(UTC)
    finally:
        await _cleanup_users(email)
