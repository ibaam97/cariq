from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import User, VehicleLookupGlobalCounter, VehicleLookupUserCounter
from app.services.vehicle_lookup.quota import (
    LookupBudgetExhausted,
    LookupQuotaExceeded,
    reserve_lookup,
)


async def _create_user(email: str) -> User:
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="IE", password_hash="hash")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def _cleanup(*emails: str) -> None:
    async with AsyncSessionLocal() as session:
        await session.execute(delete(User).where(User.email.in_(list(emails))))
        await session.execute(delete(VehicleLookupGlobalCounter))
        await session.commit()


@pytest.mark.asyncio
async def test_per_user_cap_is_enforced_without_consuming_rejected_reservation(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_per_user_cap", 1)
    monkeypatch.setattr(settings, "motorcheck_global_cap", 10)
    email = f"lookup-per-user-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            await reserve_lookup(session, str(user.id))
        async with AsyncSessionLocal() as session:
            with pytest.raises(LookupQuotaExceeded):
                await reserve_lookup(session, str(user.id))
        async with AsyncSessionLocal() as session:
            count = (await session.execute(select(VehicleLookupUserCounter.count))).scalar_one()
        assert count == 1
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_global_cap_is_enforced_without_consuming_rejected_reservation(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_per_user_cap", 10)
    monkeypatch.setattr(settings, "motorcheck_global_cap", 1)
    emails = (f"lookup-global-a-{uuid4()}@test.local", f"lookup-global-b-{uuid4()}@test.local")
    user_a, user_b = await asyncio.gather(*(_create_user(email) for email in emails))

    try:
        async with AsyncSessionLocal() as session:
            await reserve_lookup(session, str(user_a.id))
        async with AsyncSessionLocal() as session:
            with pytest.raises(LookupBudgetExhausted):
                await reserve_lookup(session, str(user_b.id))
        async with AsyncSessionLocal() as session:
            count = (await session.execute(select(VehicleLookupGlobalCounter.count))).scalar_one()
        assert count == 1
    finally:
        await _cleanup(*emails)


@pytest.mark.asyncio
async def test_concurrent_reservations_on_last_global_slot_allow_exactly_one(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_per_user_cap", 10)
    monkeypatch.setattr(settings, "motorcheck_global_cap", 1)
    emails = (f"lookup-race-a-{uuid4()}@test.local", f"lookup-race-b-{uuid4()}@test.local")
    user_a, user_b = await asyncio.gather(*(_create_user(email) for email in emails))

    async def reserve(user_id: str) -> str:
        async with AsyncSessionLocal() as session:
            try:
                await reserve_lookup(session, user_id)
                return "ok"
            except LookupBudgetExhausted:
                return "exhausted"

    try:
        results = await asyncio.gather(reserve(str(user_a.id)), reserve(str(user_b.id)))
        assert sorted(results) == ["exhausted", "ok"]
    finally:
        await _cleanup(*emails)
