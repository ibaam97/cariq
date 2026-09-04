from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import delete, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import (
    ExternalAPICall,
    User,
    VehicleLookup,
    VehicleLookupGlobalCounter,
    VehicleLookupUserCounter,
)
from app.services.vehicle_lookup.client import (
    MotorCheckClientError,
    MotorCheckNotFoundError,
)
from app.services.vehicle_lookup.store import VehicleLookupValidationError, lookup_vehicle

FIXTURE_PATH = Path(__file__).parents[2] / "fixtures" / "motorcheck_identity_vin_ie.json"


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
        await session.execute(delete(VehicleLookup))
        await session.execute(delete(VehicleLookupGlobalCounter))
        await session.commit()


@pytest.mark.asyncio
async def test_disabled_lookup_is_unavailable_without_a_call(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", False)
    email = f"lookup-disabled-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            result = await lookup_vehicle(session, str(user.id), "07D68055")
        assert result.reason == "disabled"
        async with AsyncSessionLocal() as session:
            assert (await session.execute(select(VehicleLookupUserCounter))).scalars().all() == []
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_invalid_registration_does_not_consume_quota(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)
    email = f"lookup-invalid-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            with pytest.raises(VehicleLookupValidationError):
                await lookup_vehicle(session, str(user.id), "not a registration")
        async with AsyncSessionLocal() as session:
            assert (await session.execute(select(VehicleLookupUserCounter))).scalars().all() == []
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_cache_hit_does_not_consume_quota(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)
    monkeypatch.setattr(settings, "motorcheck_use_fixture", True)
    email = f"lookup-cache-{uuid4()}@test.local"
    user = await _create_user(email)

    try:
        async with AsyncSessionLocal() as session:
            await lookup_vehicle(session, str(user.id), "07D68055")
        async with AsyncSessionLocal() as session:
            await lookup_vehicle(session, str(user.id), "07 D-68055")
        async with AsyncSessionLocal() as session:
            assert (await session.execute(select(VehicleLookupUserCounter))).scalars().all() == []
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_cache_refetches_after_30_days_but_not_before(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)
    monkeypatch.setattr(settings, "motorcheck_use_fixture", True)
    email = f"lookup-ttl-{uuid4()}@test.local"
    user = await _create_user(email)
    raw_response = json.loads(FIXTURE_PATH.read_text())
    now = datetime(2026, 9, 1, tzinfo=UTC)

    try:
        async with AsyncSessionLocal() as session:
            session.add(
                VehicleLookup(
                    reg_normalised="07D68055",
                    raw_response=raw_response,
                    fetched_at=now - timedelta(days=29),
                    requested_by_user_id=user.id,
                )
            )
            await session.commit()
            await lookup_vehicle(session, str(user.id), "07D68055", now=now)
        async with AsyncSessionLocal() as session:
            assert (await session.execute(select(VehicleLookupUserCounter))).scalars().all() == []
            cached = (await session.execute(select(VehicleLookup))).scalar_one()
            cached.fetched_at = now - timedelta(days=31)
            await session.commit()
        async with AsyncSessionLocal() as session:
            await lookup_vehicle(session, str(user.id), "07D68055", now=now)
        async with AsyncSessionLocal() as session:
            assert (await session.execute(select(VehicleLookupUserCounter))).scalars().all() == []
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_client_failure_is_unavailable_with_one_recorded_attempt(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)
    email = f"lookup-failure-{uuid4()}@test.local"
    user = await _create_user(email)
    attempts = 0

    async def fail_once(_: str) -> dict[str, object]:
        nonlocal attempts
        attempts += 1
        raise MotorCheckClientError("expired key", status_code=401)

    monkeypatch.setattr("app.services.vehicle_lookup.store.fetch_identity", fail_once)
    try:
        async with AsyncSessionLocal() as session:
            result = await lookup_vehicle(session, str(user.id), "07D68055")
        assert result.reason == "lookup_failed"
        assert attempts == 1
        async with AsyncSessionLocal() as session:
            call = (
                await session.execute(
                    select(ExternalAPICall).where(ExternalAPICall.user_id == user.id)
                )
            ).scalar_one()
        assert call.service == "motorcheck"
        assert call.operation == "identity_lookup"
        assert call.status_code == 401
        assert call.status == "failed"
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_not_found_error_returns_not_found_reason_and_is_not_cached(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)
    email = f"lookup-notfound-{uuid4()}@test.local"
    user = await _create_user(email)

    async def fail_not_found(_: str) -> dict[str, object]:
        raise MotorCheckNotFoundError("Vehicle not found in database", status_code=404)

    monkeypatch.setattr("app.services.vehicle_lookup.store.fetch_identity", fail_not_found)
    try:
        async with AsyncSessionLocal() as session:
            result = await lookup_vehicle(session, str(user.id), "07D68055")
        assert result.reason == "not_found"
        async with AsyncSessionLocal() as session:
            lookups = (
                (
                    await session.execute(
                        select(VehicleLookup).where(VehicleLookup.reg_normalised == "07D68055")
                    )
                )
                .scalars()
                .all()
            )
            assert lookups == []
    finally:
        await _cleanup(email)


@pytest.mark.asyncio
async def test_500_or_garbage_404_returns_lookup_failed(monkeypatch) -> None:
    monkeypatch.setattr(settings, "motorcheck_enabled", True)
    monkeypatch.setattr(settings, "motorcheck_use_fixture", False)
    email = f"lookup-garbage-{uuid4()}@test.local"
    user = await _create_user(email)

    async def fail_garbage(_: str) -> dict[str, object]:
        raise MotorCheckClientError("HTML Not Found", status_code=404)

    monkeypatch.setattr("app.services.vehicle_lookup.store.fetch_identity", fail_garbage)
    try:
        async with AsyncSessionLocal() as session:
            result = await lookup_vehicle(session, str(user.id), "07D68055")
        assert result.reason == "lookup_failed"
    finally:
        await _cleanup(email)
