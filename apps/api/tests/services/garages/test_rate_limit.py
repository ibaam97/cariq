from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import delete, select

from app.core.security import hash_password
from app.db.session import AsyncSessionLocal
from app.models import GarageSearchUserCounter, User
from app.services.garages.rate_limit import _hour_key, reserve_garage_search


async def test_counter_uses_utc_hour_key_and_resets_on_next_hour() -> None:
    email = f"garage-limit-{uuid4()}@cariq.test"
    before_hour = datetime(2026, 10, 20, 10, 59, tzinfo=UTC)
    after_hour = datetime(2026, 10, 20, 11, 0, tzinfo=UTC)
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="IE", password_hash=hash_password("test-password"))
        session.add(user)
        await session.commit()
        user_id = str(user.id)

    try:
        async with AsyncSessionLocal() as session:
            await reserve_garage_search(session, user_id, now=before_hour)
        async with AsyncSessionLocal() as session:
            await reserve_garage_search(session, user_id, now=after_hour)
        assert _hour_key(before_hour) != _hour_key(after_hour)

        async with AsyncSessionLocal() as session:
            counts = list(
                (
                    await session.execute(
                        select(GarageSearchUserCounter.hour_key, GarageSearchUserCounter.count)
                        .where(GarageSearchUserCounter.user_id == UUID(user_id))
                        .order_by(GarageSearchUserCounter.hour_key)
                    )
                ).all()
            )
        assert counts == [("2026-10-20-10", 1), ("2026-10-20-11", 1)]
    finally:
        async with AsyncSessionLocal() as session:
            await session.execute(delete(User).where(User.id == UUID(user_id)))
            await session.commit()
