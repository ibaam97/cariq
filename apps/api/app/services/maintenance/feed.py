from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Car, MaintenanceSchedule, ReminderNotification, User
from app.schemas.reminders import ReminderFeedItem, ReminderFeedResponse
from app.services.maintenance.presets import get_presets
from app.services.maintenance.store import MaintenanceNotFoundError
from app.services.user_context import get_user_country


def _humanize_type(type_value: str) -> str:
    return type_value.replace("_", " ").title()


def _car_label(car: Car) -> str:
    return f"{car.year} {car.make} {car.model}"


async def _labels_for_user(db: AsyncSession, user_id: str) -> dict[str, str]:
    user_stmt = select(User).where(User.id == UUID(user_id))
    user = (await db.execute(user_stmt)).scalar_one_or_none()
    if user is None:
        raise MaintenanceNotFoundError("User not found")

    country = get_user_country(user)
    return {preset.type: preset.label for preset in get_presets(country)}


async def get_reminders_feed(
    db: AsyncSession,
    user_id: str,
    *,
    today: date,
    limit: int = 50,
) -> ReminderFeedResponse:
    user_uuid = UUID(user_id)
    labels = await _labels_for_user(db, user_id)

    unread_stmt = select(func.count()).select_from(ReminderNotification).where(
        ReminderNotification.user_id == user_uuid,
        ReminderNotification.read_at.is_(None),
    )
    unread_count = int((await db.execute(unread_stmt)).scalar_one())

    feed_stmt = (
        select(ReminderNotification, MaintenanceSchedule, Car)
        .join(MaintenanceSchedule, ReminderNotification.schedule_id == MaintenanceSchedule.id)
        .join(Car, MaintenanceSchedule.car_id == Car.id)
        .where(ReminderNotification.user_id == user_uuid, Car.user_id == user_uuid)
        .order_by(ReminderNotification.created_at.desc())
        .limit(limit)
    )
    rows = (await db.execute(feed_stmt)).all()

    items: list[ReminderFeedItem] = []
    for notification, schedule, car in rows:
        days_overdue = max((today - notification.due_date).days, 0)
        items.append(
            ReminderFeedItem(
                id=notification.id,
                schedule_id=notification.schedule_id,
                car_id=schedule.car_id,
                car_label=_car_label(car),
                type=schedule.type,
                label=labels.get(schedule.type, _humanize_type(schedule.type)),
                due_date=notification.due_date,
                kind=notification.kind,
                days_overdue=days_overdue,
                read_at=notification.read_at,
                created_at=notification.created_at,
            )
        )

    return ReminderFeedResponse(unread_count=unread_count, items=items)


async def mark_reminder_read(db: AsyncSession, user_id: str, reminder_id: UUID) -> bool:
    user_uuid = UUID(user_id)
    stmt = select(ReminderNotification).where(
        ReminderNotification.id == reminder_id,
        ReminderNotification.user_id == user_uuid,
    )
    reminder = (await db.execute(stmt)).scalar_one_or_none()
    if reminder is None:
        return False

    if reminder.read_at is None:
        reminder.read_at = datetime.now(UTC)
        await db.commit()

    return True


async def mark_all_reminders_read(db: AsyncSession, user_id: str) -> int:
    user_uuid = UUID(user_id)
    stmt = select(ReminderNotification).where(
        ReminderNotification.user_id == user_uuid,
        ReminderNotification.read_at.is_(None),
    )
    reminders = list((await db.execute(stmt)).scalars().all())

    if not reminders:
        return 0

    now = datetime.now(UTC)
    for reminder in reminders:
        reminder.read_at = now

    await db.commit()
    return len(reminders)
