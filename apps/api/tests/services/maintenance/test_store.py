from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, text

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models import Car, MaintenanceEvent, MaintenanceSchedule, User
from app.schemas.maintenance import MaintenanceScheduleCreate, MaintenanceScheduleUpdate
from app.services.maintenance.store import (
    MaintenanceConflictError,
    MaintenanceNotFoundError,
    create_schedule_for_car,
    delete_schedule,
    get_presets_for_user,
    get_schedule_or_404,
    list_schedule_history,
    list_schedules_for_car,
    patch_schedule,
)
from app.services.user_context import UnsupportedCountryError


async def _create_user(email: str, *, country: str = "GB") -> User:
    async with AsyncSessionLocal() as session:
        user = User(email=email, country=country, password_hash=hash_password("pw"))
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _create_car(
    user_id: UUID,
    *,
    year: int = 2020,
    mileage: int | None = 45_000,
    annual_mileage_rate: int | None = None,
) -> Car:
    async with AsyncSessionLocal() as session:
        car = Car(
            user_id=user_id,
            make="Ford",
            model="Focus",
            year=year,
            mileage=mileage,
            annual_mileage_rate=annual_mileage_rate,
            fuel_type="petrol",
        )
        session.add(car)
        await session.commit()
        await session.refresh(car)
        return car


async def _cleanup_users(*emails: str) -> None:
    if not emails:
        return
    async with AsyncSessionLocal() as session:
        await session.execute(
            text("delete from users where email = any(:emails)"), {"emails": list(emails)}
        )
        await session.commit()


@pytest.mark.asyncio
async def test_get_schedule_or_404_enforces_ownership_with_car_join() -> None:
    email_a = f"maint-own-a-{uuid4()}@test.local"
    email_b = f"maint-own-b-{uuid4()}@test.local"
    user_a = await _create_user(email_a)
    user_b = await _create_user(email_b)
    car = await _create_car(user_a.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user_a.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="mot",
                    known_next_due_date=date(2026, 9, 1),
                ),
                today=date(2026, 8, 6),
            )

        async with AsyncSessionLocal() as session:
            owned = await get_schedule_or_404(session, str(user_a.id), schedule.id)
            assert owned.id == schedule.id

            with pytest.raises(MaintenanceNotFoundError):
                await get_schedule_or_404(session, str(user_b.id), schedule.id)
    finally:
        await _cleanup_users(email_a, email_b)


@pytest.mark.asyncio
async def test_create_schedule_from_preset_projects_next_due() -> None:
    email = f"maint-create-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="oil_change",
                    last_completed_at=date(2026, 1, 1),
                    last_completed_mileage=50_000,
                ),
                today=date(2026, 8, 6),
            )

            assert schedule.next_due_date == date(2027, 1, 1)
            assert schedule.next_due_mileage == 60_000
            assert schedule.due_date_overridden is False
            assert schedule.roll_policy == "from_completion"
            assert schedule.renewal_strategy is None
            assert schedule.early_renewal_grace_days is None
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_get_presets_for_user_uses_persisted_country_gb_and_ie() -> None:
    email_gb = f"maint-presets-gb-{uuid4()}@test.local"
    email_ie = f"maint-presets-ie-{uuid4()}@test.local"
    user_gb = await _create_user(email_gb, country="GB")
    user_ie = await _create_user(email_ie, country="IE")

    try:
        async with AsyncSessionLocal() as session:
            gb_presets = await get_presets_for_user(session, str(user_gb.id))
            ie_presets = await get_presets_for_user(session, str(user_ie.id))

        assert {preset.type for preset in gb_presets} == {
            "mot",
            "road_tax",
            "insurance",
            "full_service",
            "oil_change",
            "brake_fluid",
            "cambelt",
        }
        assert {preset.type for preset in ie_presets} == {
            "nct",
            "motor_tax",
            "insurance",
            "full_service",
            "oil_change",
            "brake_fluid",
            "cambelt",
        }
    finally:
        await _cleanup_users(email_gb, email_ie)


@pytest.mark.asyncio
async def test_get_presets_for_user_raises_on_unsupported_country(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    email = f"maint-presets-unsupported-{uuid4()}@test.local"
    user = await _create_user(email, country="GB")

    try:
        async with AsyncSessionLocal() as session:
            def _raise_unsupported(_user: User) -> str:
                raise UnsupportedCountryError(
                    "Unsupported country code 'FR'. Supported countries: GB, IE."
                )

            monkeypatch.setattr(
                "app.services.maintenance.store.get_user_country", _raise_unsupported
            )

            with pytest.raises(UnsupportedCountryError):
                await get_presets_for_user(session, str(user.id))
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_create_schedule_with_known_due_date_sets_override_true() -> None:
    email = f"maint-known-due-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="mot",
                    known_next_due_date=date(2026, 12, 15),
                ),
                today=date(2026, 8, 6),
            )

            assert schedule.next_due_date == date(2026, 12, 15)
            assert schedule.next_due_mileage is None
            assert schedule.due_date_overridden is True
            assert schedule.roll_policy == "from_due_date"
            assert schedule.early_renewal_grace_days == 31
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_create_schedule_rejects_duplicate_active_type_for_same_car() -> None:
    email = f"maint-dup-{uuid4()}@test.local"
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
                    known_next_due_date=date(2026, 12, 1),
                ),
                today=date(2026, 8, 6),
            )

            with pytest.raises(MaintenanceConflictError):
                await create_schedule_for_car(
                    session,
                    str(user.id),
                    car.id,
                    MaintenanceScheduleCreate(
                        type="mot",
                        known_next_due_date=date(2027, 1, 1),
                    ),
                    today=date(2026, 8, 6),
                )
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_list_schedules_orders_pending_first_and_computes_flags() -> None:
    email = f"maint-list-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            first = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 8, 1)),
                today=date(2026, 8, 6),
            )
            second = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="insurance", known_next_due_date=date(2026, 9, 1)),
                today=date(2026, 8, 6),
            )

            first.status = "dismissed"
            await session.commit()

            schedules = await list_schedules_for_car(
                session,
                str(user.id),
                car.id,
                today=date(2026, 8, 6),
            )

            assert [s.id for s in schedules] == [second.id, first.id]
            assert schedules[0].is_overdue is False
            assert schedules[0].days_until_due == 26
            assert schedules[1].is_overdue is True
            assert schedules[1].days_until_due == -5
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_patch_schedule_sets_override_when_next_due_date_is_explicit() -> None:
    email = f"maint-patch-due-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="oil_change",
                    last_completed_at=date(2026, 1, 1),
                    last_completed_mileage=50_000,
                ),
                today=date(2026, 8, 6),
            )

            patched = await patch_schedule(
                session,
                str(user.id),
                schedule.id,
                MaintenanceScheduleUpdate(next_due_date=date(2026, 10, 10)),
                today=date(2026, 8, 6),
            )

            assert patched.next_due_date == date(2026, 10, 10)
            assert patched.due_date_overridden is True
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_patch_schedule_reprojects_on_interval_change_when_not_overridden() -> None:
    email = f"maint-patch-reproject-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(
                    type="oil_change",
                    last_completed_at=date(2026, 1, 1),
                    last_completed_mileage=50_000,
                ),
                today=date(2026, 8, 6),
            )

            patched = await patch_schedule(
                session,
                str(user.id),
                schedule.id,
                MaintenanceScheduleUpdate(interval_miles=20_000),
                today=date(2026, 8, 6),
            )

            assert patched.next_due_mileage == 70_000

            list_rows = await list_schedules_for_car(
                session,
                str(user.id),
                car.id,
                today=date(2026, 8, 6),
            )
            assert list_rows[0].due_date_overridden is False
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_create_schedule_uses_car_annual_mileage_rate_or_honest_default() -> None:
    email_fast = f"maint-rate-fast-{uuid4()}@test.local"
    email_default = f"maint-rate-default-{uuid4()}@test.local"
    user_fast = await _create_user(email_fast)
    user_default = await _create_user(email_default)
    car_fast = await _create_car(user_fast.id, annual_mileage_rate=20_000)
    car_default = await _create_car(user_default.id, annual_mileage_rate=None)

    try:
        async with AsyncSessionLocal() as session:
            fast_schedule = await create_schedule_for_car(
                session,
                str(user_fast.id),
                car_fast.id,
                MaintenanceScheduleCreate(
                    type="oil_change",
                    last_completed_at=date(2026, 1, 1),
                    last_completed_mileage=50_000,
                ),
                today=date(2026, 8, 6),
            )

        async with AsyncSessionLocal() as session:
            default_schedule = await create_schedule_for_car(
                session,
                str(user_default.id),
                car_default.id,
                MaintenanceScheduleCreate(
                    type="oil_change",
                    last_completed_at=date(2026, 1, 1),
                    last_completed_mileage=50_000,
                ),
                today=date(2026, 8, 6),
            )

        assert fast_schedule.next_due_date == date(2026, 7, 2)
        assert default_schedule.next_due_date == date(2027, 1, 1)
    finally:
        await _cleanup_users(email_fast, email_default)


@pytest.mark.asyncio
async def test_patch_schedule_interval_change_does_not_overwrite_override() -> None:
    email = f"maint-patch-override-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 12, 1)),
                today=date(2026, 8, 6),
            )

            patched = await patch_schedule(
                session,
                str(user.id),
                schedule.id,
                MaintenanceScheduleUpdate(interval_months=18),
                today=date(2026, 8, 6),
            )

            assert patched.next_due_date == date(2026, 12, 1)
            assert patched.due_date_overridden is True
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_patch_schedule_and_history_are_ownership_scoped() -> None:
    email_a = f"maint-scope-a-{uuid4()}@test.local"
    email_b = f"maint-scope-b-{uuid4()}@test.local"
    user_a = await _create_user(email_a)
    user_b = await _create_user(email_b)
    car = await _create_car(user_a.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user_a.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 12, 1)),
                today=date(2026, 8, 6),
            )

            with pytest.raises(MaintenanceNotFoundError):
                await patch_schedule(
                    session,
                    str(user_b.id),
                    schedule.id,
                    MaintenanceScheduleUpdate(note="attempt"),
                    today=date(2026, 8, 6),
                )

            with pytest.raises(MaintenanceNotFoundError):
                await list_schedule_history(session, str(user_b.id), schedule.id)
    finally:
        await _cleanup_users(email_a, email_b)


@pytest.mark.asyncio
async def test_list_schedule_history_returns_newest_first() -> None:
    email = f"maint-history-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 12, 1)),
                today=date(2026, 8, 6),
            )

            older = MaintenanceEvent(
                schedule_id=schedule.id,
                completed_at=date(2026, 1, 1),
                mileage_at_completion=10_000,
                note="older",
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
            newer = MaintenanceEvent(
                schedule_id=schedule.id,
                completed_at=date(2026, 2, 1),
                mileage_at_completion=11_000,
                note="newer",
                created_at=datetime(2026, 2, 1, tzinfo=UTC),
            )
            session.add_all([older, newer])
            await session.commit()

            history = await list_schedule_history(session, str(user.id), schedule.id)

            assert [event.note for event in history] == ["newer", "older"]
    finally:
        await _cleanup_users(email)


@pytest.mark.asyncio
async def test_delete_schedule_removes_row() -> None:
    email = f"maint-delete-{uuid4()}@test.local"
    user = await _create_user(email)
    car = await _create_car(user.id)

    try:
        async with AsyncSessionLocal() as session:
            schedule = await create_schedule_for_car(
                session,
                str(user.id),
                car.id,
                MaintenanceScheduleCreate(type="mot", known_next_due_date=date(2026, 12, 1)),
                today=date(2026, 8, 6),
            )

            deleted = await delete_schedule(session, str(user.id), schedule.id)
            assert deleted is True

            exists_stmt = select(MaintenanceSchedule).where(MaintenanceSchedule.id == schedule.id)
            exists = (await session.execute(exists_stmt)).scalar_one_or_none()
            assert exists is None
    finally:
        await _cleanup_users(email)