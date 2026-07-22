from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UsageCounter, User
from app.schemas.diagnosis import UsageOut

FREE_MONTHLY_QUOTA = 3


class QuotaExceededError(RuntimeError):
    pass


def _current_month(now: datetime | None = None) -> str:
    resolved_now = now or datetime.now(UTC)
    return resolved_now.strftime("%Y-%m")


def _first_of_next_month(now: datetime) -> str:
    # Derived from the month key — we never store a reset timestamp.
    if now.month == 12:
        return date(now.year + 1, 1, 1).isoformat()
    return date(now.year, now.month + 1, 1).isoformat()



async def check_and_reserve_quota(
    db: AsyncSession,
    user_id: str,
    *,
    now: datetime | None = None,
) -> None:
    user_tier_stmt = select(User.tier).where(User.id == UUID(user_id))
    tier = (await db.execute(user_tier_stmt)).scalar_one_or_none()

    # TODO: If tiering logic moves out of users.tier, update this bypass source.
    if tier == "pro":
        return

    month = _current_month(now)

    upsert_stmt = (
        pg_insert(UsageCounter)
        .values(user_id=UUID(user_id), month=month, count=1)
        .on_conflict_do_update(
            index_elements=[UsageCounter.user_id, UsageCounter.month],
            set_={"count": UsageCounter.count + 1},
        )
        .returning(UsageCounter.count)
    )
    new_count = (await db.execute(upsert_stmt)).scalar_one()
    await db.commit()

    # This intentionally does not decrement if over quota; staying over is safe and simple.
    if new_count > FREE_MONTHLY_QUOTA:
        raise QuotaExceededError("Monthly diagnosis quota exceeded")


async def get_usage(
    db: AsyncSession,
    user_id: str,
    *,
    now: datetime | None = None,
) -> UsageOut:
    resolved_now = now or datetime.now(UTC)
    month = _current_month(resolved_now)

    tier = (
        await db.execute(select(User.tier).where(User.id == UUID(user_id)))
    ).scalar_one_or_none()
    # TODO: Pro — if tiering moves off users.tier, update this source.
    is_pro = tier == "pro"

    used = (
        await db.execute(
            select(UsageCounter.count).where(
                UsageCounter.user_id == UUID(user_id),
                UsageCounter.month == month,
            )
        )
    ).scalar_one_or_none() or 0

    if is_pro:
        limit: int | None = None
        remaining: int | None = None
    else:
        limit = FREE_MONTHLY_QUOTA
        remaining = max(0, FREE_MONTHLY_QUOTA - used)

    return UsageOut(
        month=month,
        used=used,
        limit=limit,
        remaining=remaining,
        resets_on=_first_of_next_month(resolved_now),
        is_pro=is_pro,
    )
