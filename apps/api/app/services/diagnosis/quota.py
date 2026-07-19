from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import UsageCounter, User

FREE_MONTHLY_QUOTA = 3


class QuotaExceededError(RuntimeError):
    pass


def _current_month(now: datetime | None = None) -> str:
    resolved_now = now or datetime.now(UTC)
    return resolved_now.strftime("%Y-%m")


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
