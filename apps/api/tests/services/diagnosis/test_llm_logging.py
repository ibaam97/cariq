from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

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


class _ScalarResult:
    def __init__(self, value: int) -> None:
        self._value = value

    def scalar_one(self) -> int:
        return self._value


class _SpendSession:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.rows = rows

    async def execute(self, statement: object) -> _ScalarResult:
        compiled = statement.compile()
        params = dict(compiled.params)

        cutoff = next(v for v in params.values() if isinstance(v, datetime))
        feature = next(v for v in params.values() if v == "diagnosis")

        total = 0
        for row in self.rows:
            if row["feature"] == feature and row["created_at"] >= cutoff:
                total += int(row["cost_pence"])
        return _ScalarResult(total)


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
        cost_pence=1,
        latency_ms=12,
        status="success",
        trace_id="trace-1",
    )

    assert len(session.added) == 1
    assert session.commits == 1
    assert session.rollbacks == 0

    row = session.added[0]
    assert getattr(row, "user_id") == user_id
    assert getattr(row, "feature") == "diagnosis"
    assert getattr(row, "provider") == "anthropic"
    assert getattr(row, "model") == "claude-sonnet-4-6"
    assert getattr(row, "status") == "success"
    assert getattr(row, "error_type") is None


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
        cost_pence=0,
        latency_ms=2,
        status="error",
        error_type="RuntimeError",
    )

    assert session.commits == 1
    assert session.rollbacks == 1
    assert len(captured) == 1
    assert isinstance(captured[0], RuntimeError)


async def test_diagnosis_spend_today_pence_sums_only_todays_diagnosis_rows() -> None:
    # Fixed reference time so the test is deterministic regardless of wall clock
    # (rows built relative to real now can straddle UTC midnight in the CI hour).
    now = datetime(2026, 7, 20, 12, 0, tzinfo=timezone.utc)
    rows = [
        {
            "feature": "diagnosis",
            "created_at": now - timedelta(hours=1),
            "cost_pence": 120,
        },
        {
            "feature": "diagnosis",
            "created_at": now - timedelta(hours=2),
            "cost_pence": 80,
        },
        {
            "feature": "other",
            "created_at": now - timedelta(hours=1),
            "cost_pence": 500,
        },
        {
            "feature": "diagnosis",
            "created_at": now - timedelta(days=1, minutes=1),
            "cost_pence": 999,
        },
    ]
    session = _SpendSession(rows)

    total = await llm_logging.diagnosis_spend_today_pence(session, now=now)

    assert total == 200


async def test_is_over_daily_cap_uses_configured_cap(monkeypatch: pytest.MonkeyPatch) -> None:
    async def _fake_spend(_: object) -> int:
        return 600

    monkeypatch.setattr(llm_logging, "diagnosis_spend_today_pence", _fake_spend)
    monkeypatch.setattr(llm_logging.settings, "daily_llm_budget_pence", 500)

    assert await llm_logging.is_over_daily_cap(object()) is True