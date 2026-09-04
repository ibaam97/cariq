from __future__ import annotations

from datetime import UTC, datetime, timedelta
from time import perf_counter
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import ExternalAPICall, VehicleLookup, VehicleLookupUserCounter
from app.schemas.vehicle_lookup import VehicleLookupResult, VehicleLookupUnavailable
from app.services.vehicle_lookup.client import (
    MotorCheckClientError,
    MotorCheckNotFoundError,
    fetch_identity,
)
from app.services.vehicle_lookup.mapper import map_identity_response
from app.services.vehicle_lookup.quota import (
    LookupBudgetExhausted,
    LookupQuotaExceeded,
    reserve_lookup,
)
from app.services.vehicle_lookup.validation import is_plausible_irish_reg, normalise_reg

CACHE_TTL = timedelta(days=30)


class VehicleLookupValidationError(RuntimeError):
    pass


async def _remaining_user_lookups(db: AsyncSession, user_id: str) -> int:
    used = (
        await db.execute(
            select(VehicleLookupUserCounter.count).where(
                VehicleLookupUserCounter.user_id == UUID(user_id)
            )
        )
    ).scalar_one_or_none() or 0
    return max(0, settings.motorcheck_per_user_cap - used)


async def _record_outbound_attempt(
    db: AsyncSession,
    *,
    user_id: str,
    status_code: int | None,
    latency_ms: int,
    status: str,
    error_type: str | None = None,
) -> None:
    db.add(
        ExternalAPICall(
            user_id=UUID(user_id),
            service="motorcheck",
            operation="identity_lookup",
            status_code=status_code,
            latency_ms=latency_ms,
            status=status,
            error_type=error_type,
        )
    )
    await db.commit()


async def lookup_vehicle(
    db: AsyncSession,
    user_id: str,
    raw_reg: str,
    *,
    now: datetime | None = None,
) -> VehicleLookupResult | VehicleLookupUnavailable:
    if not settings.motorcheck_enabled:
        return VehicleLookupUnavailable(
            reason="disabled",
            remaining_user_lookups=await _remaining_user_lookups(db, user_id),
        )

    reg_normalised = normalise_reg(raw_reg)
    if not is_plausible_irish_reg(reg_normalised):
        raise VehicleLookupValidationError("Enter a plausible Irish registration number")

    resolved_now = now or datetime.now(UTC)
    cached = (
        await db.execute(
            select(VehicleLookup).where(VehicleLookup.reg_normalised == reg_normalised)
        )
    ).scalar_one_or_none()
    if cached is not None and cached.fetched_at >= resolved_now - CACHE_TTL:
        return map_identity_response(cached.raw_response, reg_normalised=reg_normalised)

    if settings.motorcheck_use_fixture:
        try:
            raw_response = await fetch_identity(reg_normalised)
        except MotorCheckNotFoundError:
            return VehicleLookupUnavailable(
                reason="not_found",
                remaining_user_lookups=await _remaining_user_lookups(db, user_id),
            )
        except MotorCheckClientError:
            return VehicleLookupUnavailable(
                reason="lookup_failed",
                remaining_user_lookups=await _remaining_user_lookups(db, user_id),
            )
    else:
        try:
            await reserve_lookup(db, user_id)
        except LookupQuotaExceeded:
            return VehicleLookupUnavailable(reason="quota_exceeded", remaining_user_lookups=0)
        except LookupBudgetExhausted:
            return VehicleLookupUnavailable(
                reason="budget_exhausted",
                remaining_user_lookups=await _remaining_user_lookups(db, user_id),
            )

        started_at = perf_counter()
        try:
            raw_response = await fetch_identity(reg_normalised)
        except MotorCheckNotFoundError as exc:
            await _record_outbound_attempt(
                db,
                user_id=user_id,
                status_code=exc.status_code,
                latency_ms=int((perf_counter() - started_at) * 1000),
                status="failed",
                error_type="NO_VEHICLE_DATA",
            )
            return VehicleLookupUnavailable(
                reason="not_found",
                remaining_user_lookups=await _remaining_user_lookups(db, user_id),
            )
        except MotorCheckClientError as exc:
            await _record_outbound_attempt(
                db,
                user_id=user_id,
                status_code=exc.status_code,
                latency_ms=int((perf_counter() - started_at) * 1000),
                status="failed",
                error_type=type(exc).__name__,
            )
            return VehicleLookupUnavailable(
                reason="lookup_failed",
                remaining_user_lookups=await _remaining_user_lookups(db, user_id),
            )
        await _record_outbound_attempt(
            db,
            user_id=user_id,
            status_code=200,
            latency_ms=int((perf_counter() - started_at) * 1000),
            status="succeeded",
        )

    if cached is None:
        db.add(
            VehicleLookup(
                reg_normalised=reg_normalised,
                raw_response=raw_response,
                fetched_at=resolved_now,
                requested_by_user_id=UUID(user_id),
            )
        )
    else:
        cached.raw_response = raw_response
        cached.fetched_at = resolved_now
        cached.requested_by_user_id = UUID(user_id)
    await db.commit()
    return map_identity_response(raw_response, reg_normalised=reg_normalised)
