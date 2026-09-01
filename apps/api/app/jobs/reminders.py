from __future__ import annotations

from datetime import date
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.services.maintenance.notifications import create_reminder_notification, should_notify
from app.services.maintenance.store import find_due_schedules, get_schedule


def _set_last_notified_at(schedule: Any, today: date) -> None:
    schedule.last_notified_at = today


async def scan_due_reminders(ctx: dict[str, Any]) -> dict[str, int]:
    today = date.today()
    sessionmaker: async_sessionmaker[AsyncSession] = ctx["sessionmaker"]

    async with sessionmaker() as db:
        due = await find_due_schedules(db, today=today)

    # Fan out one job per schedule for retry isolation and parallelism.
    # A single loop job has no clean resume point if it fails midway.
    for schedule in due:
        await ctx["redis"].enqueue_job("notify_reminder", schedule_id=schedule.id)

    return {"enqueued": len(due)}


async def notify_reminder(ctx: dict[str, Any], *, schedule_id: UUID) -> dict[str, str]:
    today = date.today()
    sessionmaker: async_sessionmaker[AsyncSession] = ctx["sessionmaker"]

    async with sessionmaker() as db:
        schedule = await get_schedule(db, schedule_id)
        if schedule is None:
            return {"skipped": "gone"}

        if not should_notify(
            next_due_date=schedule.next_due_date,
            last_notified_at=schedule.last_notified_at,
            status=schedule.status,
            today=today,
        ):
            return {"skipped": "throttled"}

        # arq is at-least-once delivery: this guard makes redeliveries harmless.
        # Keep insert + guard update in one transaction so they cannot diverge.
        try:
            await create_reminder_notification(db, schedule, today=today)
            _set_last_notified_at(schedule, today)
            await db.commit()
        except Exception:
            await db.rollback()
            raise

        return {"notified": str(schedule.id)}
