"""Hourly abuse/cost protection for garage searches; not a product quota."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GarageSearchUserCounter

# This protects Places spend from abuse; it is not a product quota and must not be
# presented to users as a feature limit or expose its internal count.
GARAGE_SEARCHES_PER_HOUR = 20


class GarageSearchRateLimitExceeded(RuntimeError):
    pass


def _hour_key(now: datetime | None = None) -> str:
    resolved = now or datetime.now(UTC)
    if resolved.tzinfo is None:
        resolved = resolved.replace(tzinfo=UTC)
    return resolved.astimezone(UTC).strftime("%Y-%m-%d-%H")


async def reserve_garage_search(
    db: AsyncSession,
    user_id: str,
    *,
    now: datetime | None = None,
) -> None:
    statement = (
        pg_insert(GarageSearchUserCounter)
        .values(user_id=UUID(user_id), hour_key=_hour_key(now), count=1)
        .on_conflict_do_update(
            index_elements=[
                GarageSearchUserCounter.user_id,
                GarageSearchUserCounter.hour_key,
            ],
            set_={"count": GarageSearchUserCounter.count + 1},
        )
        .returning(GarageSearchUserCounter.count)
    )
    new_count = (await db.execute(statement)).scalar_one()
    await db.commit()
    if new_count > GARAGE_SEARCHES_PER_HOUR:
        raise GarageSearchRateLimitExceeded("Garage search rate limit exceeded")
