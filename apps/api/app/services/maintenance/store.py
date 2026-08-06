from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Car, MaintenanceEvent, MaintenanceSchedule, ScheduleStatus, User
from app.schemas.maintenance import (
    MaintenanceEventRead,
    MaintenancePresetOut,
    MaintenanceScheduleCreate,
    MaintenanceScheduleRead,
    MaintenanceScheduleUpdate,
    ScheduleStatus as ScheduleStatusSchema,
)
from app.services.cars import get_car_for_user
from app.services.maintenance.constants import DEFAULT_ANNUAL_MILEAGE_RATE
from app.services.maintenance.presets import Preset, get_presets
from app.services.maintenance.projection import RollPolicy, project_next_due
from app.services.user_context import UnsupportedCountryError, get_user_country


class MaintenanceNotFoundError(RuntimeError):
    pass


class MaintenanceConflictError(RuntimeError):
    pass


class MaintenanceValidationError(RuntimeError):
    pass


def _car_first_registered(car: Car) -> date:
    return date(car.year, 1, 1)


def _annual_mileage_rate_for_car(_: Car) -> int:
    return _.annual_mileage_rate or DEFAULT_ANNUAL_MILEAGE_RATE


def _find_preset(country: str, schedule_type: str) -> Preset | None:
    return next((preset for preset in get_presets(country) if preset.type == schedule_type), None)


def _to_read_model(schedule: MaintenanceSchedule, *, today: date) -> MaintenanceScheduleRead:
    days_until_due = (schedule.next_due_date - today).days
    return MaintenanceScheduleRead(
        id=schedule.id,
        car_id=schedule.car_id,
        type=schedule.type,
        interval_months=schedule.interval_months,
        interval_miles=schedule.interval_miles,
        next_due_date=schedule.next_due_date,
        next_due_mileage=schedule.next_due_mileage,
        note=schedule.note,
        roll_policy=RollPolicy(schedule.roll_policy),
        early_renewal_grace_days=schedule.early_renewal_grace_days,
        renewal_strategy=schedule.renewal_strategy,
        last_notified_at=schedule.last_notified_at,
        due_date_overridden=schedule.due_date_overridden,
        status=ScheduleStatusSchema(schedule.status),
        created_at=schedule.created_at,
        updated_at=schedule.updated_at,
        is_overdue=schedule.next_due_date < today,
        days_until_due=days_until_due,
        is_mileage_derived=(
            schedule.interval_miles is not None
            and schedule.next_due_mileage is not None
            and not schedule.due_date_overridden
        ),
    )


async def get_schedule_or_404(
    db: AsyncSession,
    user_id: str,
    schedule_id: UUID,
) -> MaintenanceSchedule:
    stmt = (
        select(MaintenanceSchedule)
        .join(Car, MaintenanceSchedule.car_id == Car.id)
        .where(MaintenanceSchedule.id == schedule_id, Car.user_id == UUID(user_id))
    )
    schedule = (await db.execute(stmt)).scalar_one_or_none()
    if schedule is None:
        raise MaintenanceNotFoundError("Maintenance schedule not found")
    return schedule


async def get_presets_for_user(db: AsyncSession, user_id: str) -> list[MaintenancePresetOut]:
    user_stmt = select(User).where(User.id == UUID(user_id))
    user = (await db.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise MaintenanceNotFoundError("User not found")

    country = get_user_country(user)
    return [
        MaintenancePresetOut(
            type=p.type,
            label=p.label,
            interval_months=p.interval_months,
            interval_miles=p.interval_miles,
            roll_policy=p.roll_policy,
            early_renewal_grace_days=p.early_renewal_grace_days,
            renewal_strategy=p.renewal_strategy,
        )
        for p in get_presets(country)
    ]


async def create_schedule_for_car(
    db: AsyncSession,
    user_id: str,
    car_id: UUID,
    payload: MaintenanceScheduleCreate,
    *,
    today: date,
) -> MaintenanceSchedule:
    car = await get_car_for_user(db, car_id, user_id)
    if car is None:
        raise MaintenanceNotFoundError("Car not found")

    user_stmt = select(User).where(User.id == UUID(user_id))
    user = (await db.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise MaintenanceNotFoundError("User not found")

    preset = _find_preset(get_user_country(user), payload.type)
    if preset is None:
        raise MaintenanceValidationError("Maintenance preset type is invalid")

    duplicate_stmt = select(MaintenanceSchedule).where(
        MaintenanceSchedule.car_id == car_id,
        MaintenanceSchedule.type == payload.type,
        MaintenanceSchedule.status == ScheduleStatus.pending,
    )
    duplicate = (await db.execute(duplicate_stmt)).scalar_one_or_none()
    if duplicate is not None:
        raise MaintenanceConflictError("Active schedule for this type already exists")

    interval_months = (
        payload.interval_months if payload.interval_months is not None else preset.interval_months
    )
    interval_miles = payload.interval_miles if payload.interval_miles is not None else preset.interval_miles
    if interval_months is None and interval_miles is None:
        raise MaintenanceValidationError("Schedule interval must include months or miles")

    if payload.known_next_due_date is not None:
        next_due_date = payload.known_next_due_date
        next_due_mileage = None
        due_date_overridden = True
        seeded_completed_at = None
        seeded_completed_mileage = None
    else:
        assert payload.last_completed_at is not None
        seeded_completed_at = payload.last_completed_at
        seeded_completed_mileage = payload.last_completed_mileage
        next_due_date, next_due_mileage = project_next_due(
            completed_at=payload.last_completed_at,
            completed_mileage=payload.last_completed_mileage,
            previous_due_date=None,
            interval_months=interval_months,
            interval_miles=interval_miles,
            annual_mileage_rate=_annual_mileage_rate_for_car(car),
            roll_policy=RollPolicy(preset.roll_policy),
            renewal_strategy=preset.renewal_strategy,
            car_first_registered=_car_first_registered(car),
            today=today,
            early_renewal_grace_days=preset.early_renewal_grace_days or 31,
        )
        due_date_overridden = False

    schedule = MaintenanceSchedule(
        car_id=car_id,
        type=payload.type,
        interval_months=interval_months,
        interval_miles=interval_miles,
        seeded_completed_at=seeded_completed_at,
        seeded_completed_mileage=seeded_completed_mileage,
        next_due_date=next_due_date,
        next_due_mileage=next_due_mileage,
        note=payload.note,
        roll_policy=preset.roll_policy,
        early_renewal_grace_days=preset.early_renewal_grace_days,
        renewal_strategy=preset.renewal_strategy,
        due_date_overridden=due_date_overridden,
        status=ScheduleStatus.pending,
    )
    db.add(schedule)
    await db.commit()
    await db.refresh(schedule)
    return schedule


async def list_schedules_for_car(
    db: AsyncSession,
    user_id: str,
    car_id: UUID,
    *,
    today: date,
) -> list[MaintenanceScheduleRead]:
    car = await get_car_for_user(db, car_id, user_id)
    if car is None:
        raise MaintenanceNotFoundError("Car not found")

    status_order = case((MaintenanceSchedule.status == ScheduleStatus.pending, 0), else_=1)
    stmt = (
        select(MaintenanceSchedule)
        .where(MaintenanceSchedule.car_id == car_id)
        .order_by(status_order, MaintenanceSchedule.next_due_date.asc(), MaintenanceSchedule.created_at.asc())
    )
    schedules = list((await db.execute(stmt)).scalars().all())
    return [_to_read_model(schedule, today=today) for schedule in schedules]


async def patch_schedule(
    db: AsyncSession,
    user_id: str,
    schedule_id: UUID,
    payload: MaintenanceScheduleUpdate,
    *,
    today: date,
) -> MaintenanceSchedule:
    schedule = await get_schedule_or_404(db, user_id, schedule_id)

    fields = payload.model_dump(exclude_unset=True)
    if not fields:
        raise MaintenanceValidationError("at least one field must be provided")

    interval_changed = False
    if "interval_months" in fields:
        schedule.interval_months = fields["interval_months"]
        interval_changed = True
    if "interval_miles" in fields:
        schedule.interval_miles = fields["interval_miles"]
        interval_changed = True
    if schedule.interval_months is None and schedule.interval_miles is None:
        raise MaintenanceValidationError("Schedule interval must include months or miles")

    if "next_due_date" in fields:
        schedule.next_due_date = fields["next_due_date"]
        schedule.due_date_overridden = True

    if "status" in fields:
        if fields["status"] is not ScheduleStatusSchema.dismissed:
            raise MaintenanceValidationError("status may only be set to dismissed")
        schedule.status = ScheduleStatus.dismissed

    if "note" in fields:
        schedule.note = fields["note"]

    if interval_changed and not schedule.due_date_overridden:
        car_stmt = select(Car).where(Car.id == schedule.car_id)
        car = (await db.execute(car_stmt)).scalar_one()

        last_event_stmt = (
            select(MaintenanceEvent)
            .where(MaintenanceEvent.schedule_id == schedule.id)
            .order_by(MaintenanceEvent.completed_at.desc(), MaintenanceEvent.created_at.desc())
            .limit(1)
        )
        last_event = (await db.execute(last_event_stmt)).scalar_one_or_none()

        completed_at = (
            last_event.completed_at
            if last_event is not None
            else schedule.seeded_completed_at or schedule.created_at.date()
        )
        completed_mileage = (
            last_event.mileage_at_completion
            if last_event is not None
            else schedule.seeded_completed_mileage
        )
        next_due_date, next_due_mileage = project_next_due(
            completed_at=completed_at,
            completed_mileage=completed_mileage,
            previous_due_date=None,
            interval_months=schedule.interval_months,
            interval_miles=schedule.interval_miles,
            annual_mileage_rate=_annual_mileage_rate_for_car(car),
            roll_policy=RollPolicy(schedule.roll_policy),
            renewal_strategy=schedule.renewal_strategy,
            car_first_registered=_car_first_registered(car),
            today=today,
            early_renewal_grace_days=schedule.early_renewal_grace_days or 31,
        )
        schedule.next_due_date = next_due_date
        schedule.next_due_mileage = next_due_mileage

    await db.commit()
    await db.refresh(schedule)
    return schedule


async def delete_schedule(db: AsyncSession, user_id: str, schedule_id: UUID) -> bool:
    schedule = await get_schedule_or_404(db, user_id, schedule_id)
    await db.delete(schedule)
    await db.commit()
    return True


async def list_schedule_history(
    db: AsyncSession,
    user_id: str,
    schedule_id: UUID,
) -> list[MaintenanceEventRead]:
    schedule = await get_schedule_or_404(db, user_id, schedule_id)
    stmt = (
        select(MaintenanceEvent)
        .where(MaintenanceEvent.schedule_id == schedule.id)
        .order_by(MaintenanceEvent.completed_at.desc(), MaintenanceEvent.created_at.desc())
    )
    events = list((await db.execute(stmt)).scalars().all())
    return [MaintenanceEventRead.model_validate(event) for event in events]