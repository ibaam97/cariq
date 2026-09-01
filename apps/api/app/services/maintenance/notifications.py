from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Car, MaintenanceSchedule, ReminderNotification


NOTIFY_THROTTLE_DAYS = 7


def should_notify(
    *,
    next_due_date: date | None,
    last_notified_at: date | None,
    status: str,
    today: date,
) -> bool:
    """Notify on the due date, then at most weekly while still outstanding."""
    if status != "pending":
        return False
    if next_due_date is None:
        return False
    if next_due_date > today:
        return False
    if last_notified_at is None:
        return True

    days_since_last_notification = (today - last_notified_at).days
    if days_since_last_notification <= 0:
        return False
    if days_since_last_notification < NOTIFY_THROTTLE_DAYS:
        return False
    return True


def notification_kind(next_due_date: date, today: date) -> str:
    if next_due_date == today:
        return "due"
    return "overdue"


async def create_reminder_notification(
    db: AsyncSession,
    schedule: MaintenanceSchedule,
    *,
    today: date,
) -> ReminderNotification:
    car_user_stmt = select(Car.user_id).where(Car.id == schedule.car_id)
    user_id = (await db.execute(car_user_stmt)).scalar_one_or_none()
    if user_id is None:
        raise ValueError("Schedule car not found while creating reminder notification")
    if schedule.next_due_date is None:
        raise ValueError("Schedule has no due date while creating reminder notification")

    notification = ReminderNotification(
        schedule_id=schedule.id,
        user_id=user_id,
        due_date=schedule.next_due_date,
        kind=notification_kind(schedule.next_due_date, today),
    )
    db.add(notification)
    return notification