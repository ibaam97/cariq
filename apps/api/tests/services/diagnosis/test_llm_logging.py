from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.db.session import AsyncSessionLocal
from app.models import LLMCall
from app.services.diagnosis import llm_logging


class _RecordingSession:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.commits = 0
        self.rollbacks = 0

    def add(self, item: object) -> None:
        self.added.append(item)

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1


class _FailingCommitSession(_RecordingSession):
    async def commit(self) -> None:
        self.commits += 1
        raise RuntimeError("commit failed")


async def test_record_llm_call_success_commits_row() -> None:
    session = _RecordingSession()
    user_id = uuid4()

    await llm_logging.record_llm_call(
        session,
        user_id=user_id,
        feature="diagnosis",
        provider="anthropic",
        model="claude-sonnet-4-6",
        prompt_version="diagnosis_v1",
        prompt_hash="abc123",
        input_tokens=100,
        output_tokens=200,
        cost_micropence=1,
        latency_ms=12,
        status="success",
        trace_id="trace-1",
    )

    assert len(session.added) == 1
    assert session.commits == 1
    assert session.rollbacks == 0

    row = session.added[0]
    assert row.user_id == user_id
    assert row.feature == "diagnosis"
    assert row.provider == "anthropic"
    assert row.model == "claude-sonnet-4-6"
    assert row.status == "success"
    assert row.error_type is None


async def test_record_llm_call_failure_is_best_effort_and_captures_exception(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session = _FailingCommitSession()
    captured: list[Exception] = []

    def _capture_exception(exc: Exception) -> None:
        captured.append(exc)

    monkeypatch.setattr(llm_logging.sentry_sdk, "capture_exception", _capture_exception)

    await llm_logging.record_llm_call(
        session,
        user_id=None,
        feature="diagnosis",
        provider="anthropic",
        model="claude-sonnet-4-6",
        prompt_version="diagnosis_v1",
        prompt_hash="abc123",
        input_tokens=0,
        output_tokens=0,
        cost_micropence=0,
        latency_ms=2,
        status="error",
        error_type="RuntimeError",
    )

    assert session.commits == 1
    assert session.rollbacks == 1
    assert len(captured) == 1
    assert isinstance(captured[0], RuntimeError)


def _spend_row(*, feature: str, created_at: datetime, cost_micropence: int, tag: str) -> LLMCall:
    return LLMCall(
        created_at=created_at,
        feature=feature,
        provider="anthropic",
        model="test-model",
        prompt_version=tag,
        prompt_hash="0" * 64,
        input_tokens=1,
        output_tokens=1,
        cost_micropence=cost_micropence,
        latency_ms=1,
        status="ok",
    )


async def test_diagnosis_spend_today_sums_todays_diagnosis_and_judge_rows() -> None:
    # A far-future UTC day so no real rows fall inside the open-ended ">= start of day".
    now = datetime(2099, 3, 10, 12, 0, tzinfo=UTC)
    tag = f"spend_test_{uuid4().hex[:12]}"
    rows = [
        _spend_row(
            feature="diagnosis",
            created_at=now - timedelta(hours=1),
            cost_micropence=120_000_000,
            tag=tag,
        ),
        _spend_row(
            feature="diagnosis",
            created_at=now - timedelta(hours=2),
            cost_micropence=80_000_000,
            tag=tag,
        ),
        _spend_row(
            feature="safety_judge",
            created_at=now - timedelta(hours=1),
            cost_micropence=7_000_000,
            tag=tag,
        ),
        _spend_row(
            feature="other",
            created_at=now - timedelta(hours=1),
            cost_micropence=500_000_000,
            tag=tag,
        ),
        _spend_row(
            feature="diagnosis",
            created_at=now - timedelta(hours=12, minutes=1),
            cost_micropence=999_000_000,
            tag=tag,
        ),
    ]
    async with AsyncSessionLocal() as session:
        session.add_all(rows)
        await session.commit()
        try:
            total = await llm_logging.diagnosis_spend_today_micropence(session, now=now)
        finally:
            await session.execute(delete(LLMCall).where(LLMCall.prompt_version == tag))
            await session.commit()

    assert total == 207_000_000


async def test_is_over_daily_cap_uses_configured_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_spend(_: object) -> int:
        return 600_000_000

    monkeypatch.setattr(llm_logging, "diagnosis_spend_today_micropence", _fake_spend)
    monkeypatch.setattr(llm_logging.settings, "daily_llm_budget_pence", 500)

    assert await llm_logging.is_over_daily_cap(object()) is True


@pytest.mark.parametrize(("spend_micropence", "over"), [(499_999_999, False), (500_000_000, True)])
async def test_is_over_daily_cap_compares_at_micropence_precision(
    monkeypatch: pytest.MonkeyPatch, spend_micropence: int, over: bool
) -> None:
    async def _fake_spend(_: object) -> int:
        return spend_micropence

    monkeypatch.setattr(llm_logging, "diagnosis_spend_today_micropence", _fake_spend)
    monkeypatch.setattr(llm_logging.settings, "daily_llm_budget_pence", 500)

    assert await llm_logging.is_over_daily_cap(object()) is over
