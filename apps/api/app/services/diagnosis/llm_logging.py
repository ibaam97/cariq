from __future__ import annotations

import contextlib
from datetime import UTC, datetime
from uuid import UUID

import sentry_sdk
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import DAILY_CAP_FEATURES, MICROPENCE_PER_PENNY
from app.models.observability import LLMCall


async def record_llm_call(
    db: AsyncSession,
    **fields: object,
) -> None:
    """Best-effort llm_calls writer.

    Observability that can break the feature is not observability.
    """
    try:
        db.add(LLMCall(**fields))
        await db.commit()
    except Exception as exc:
        with contextlib.suppress(Exception):
            await db.rollback()
        sentry_sdk.capture_exception(exc)
        return None


async def write_llm_call(
    db: AsyncSession,
    *,
    user_id: UUID | None,
    feature: str,
    provider: str,
    model: str,
    prompt_version: str,
    prompt_hash: str,
    input_tokens: int,
    output_tokens: int,
    cost_micropence: int,
    latency_ms: int,
    status: str,
    error_type: str | None = None,
    trace_id: str | None = None,
) -> bool:
    """Backward-compatible shim for callers expecting a boolean result."""
    await record_llm_call(
        db,
        user_id=user_id,
        feature=feature,
        provider=provider,
        model=model,
        prompt_version=prompt_version,
        prompt_hash=prompt_hash,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cost_micropence=cost_micropence,
        latency_ms=latency_ms,
        status=status,
        error_type=error_type,
        trace_id=trace_id,
    )
    return True


async def diagnosis_spend_today_micropence(
    db: AsyncSession, *, now: datetime | None = None
) -> int:
    """Today's (UTC) spend on the diagnosis flow: the diagnosis calls plus their safety judge."""
    resolved_now = now or datetime.now(UTC)
    start_of_utc_day = resolved_now.replace(hour=0, minute=0, second=0, microsecond=0)
    stmt = select(func.coalesce(func.sum(LLMCall.cost_micropence), 0)).where(
        LLMCall.feature.in_(DAILY_CAP_FEATURES),
        LLMCall.created_at >= start_of_utc_day,
    )
    result = await db.execute(stmt)
    return int(result.scalar_one())


async def is_over_daily_cap(db: AsyncSession) -> bool:
    # enforced at endpoint (Stage 1d)
    spend_today = await diagnosis_spend_today_micropence(db)
    return spend_today >= settings.daily_llm_budget_pence * MICROPENCE_PER_PENNY