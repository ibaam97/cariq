from __future__ import annotations

from uuid import UUID

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import VehicleLookupGlobalCounter, VehicleLookupUserCounter

MOTORCHECK_SERVICE = "motorcheck"


class LookupQuotaExceeded(RuntimeError):
    pass


class LookupBudgetExhausted(RuntimeError):
    pass


async def reserve_lookup(db: AsyncSession, user_id: str) -> None:
    """Atomically reserve one finite MotorCheck lookup in both counter scopes."""
    user_stmt = (
        pg_insert(VehicleLookupUserCounter)
        .values(user_id=UUID(user_id), count=1)
        .on_conflict_do_update(
            index_elements=[VehicleLookupUserCounter.user_id],
            set_={"count": VehicleLookupUserCounter.count + 1},
        )
        .returning(VehicleLookupUserCounter.count)
    )
    global_stmt = (
        pg_insert(VehicleLookupGlobalCounter)
        .values(service=MOTORCHECK_SERVICE, count=1)
        .on_conflict_do_update(
            index_elements=[VehicleLookupGlobalCounter.service],
            set_={"count": VehicleLookupGlobalCounter.count + 1},
        )
        .returning(VehicleLookupGlobalCounter.count)
    )

    try:
        user_count = (await db.execute(user_stmt)).scalar_one()
        if user_count > settings.motorcheck_per_user_cap:
            raise LookupQuotaExceeded("MotorCheck lookup quota exceeded")

        global_count = (await db.execute(global_stmt)).scalar_one()
        if global_count > settings.motorcheck_global_cap:
            raise LookupBudgetExhausted("MotorCheck lookup budget exhausted")

        await db.commit()
    except Exception:
        await db.rollback()
        raise
