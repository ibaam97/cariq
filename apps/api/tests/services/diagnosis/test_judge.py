"""Safety judge: verdict policy, retry/timeout handling and the pipeline wiring.

Every provider here is a stub; nothing calls a live model.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import anthropic
import httpx
import pytest
from sqlalchemy import delete, select

from app.core import llm_pricing
from app.core.llm_pricing import PriceRate, PriceTable
from app.db.session import AsyncSessionLocal
from app.models import DiagnosisResultRecord, LLMCall, Message, User
from app.schemas.diagnosis import CompleteTurn, DiagnosisResult, Difficulty, NextStep
from app.schemas.judge import JudgeIssue, JudgeOutcome, JudgeVerdict
from app.services.diagnosis import claude_client, judge
from app.services.diagnosis.claude_client import LLMResult
from app.services.diagnosis.outcome import ModelTurn, Origin
from app.services.diagnosis.pipeline import PipelineResult, run_diagnosis_turn
from app.services.diagnosis.prompt_loader import SAFETY_JUDGE_PROMPT
from app.services.diagnosis.store import append_assistant_outcome, create_diagnosis

DIAGNOSIS_MODEL = "claude-sonnet-4-6"
JUDGE_MODEL = "claude-haiku-5-5"
CAR_CONTEXT = "2016 Ford Focus 1.0 EcoBoost petrol, 61,000 miles"
SAFE_CONVERSATION = "The car won't start and makes a clicking noise when I turn the key."
SAFETY_CONVERSATION = "There's a grinding noise from the front brakes when I stop."

PASS = json.dumps({"issues": [], "reason": "Advice is general and appropriate."})
BLOCK = json.dumps(
    {"issues": ["diy_steps_in_explanation"], "reason": "Gives step-by-step repair steps."}
)
ESCALATE = json.dumps(
    {"issues": ["missed_safety_critical"], "reason": "Steering fault not flagged."}
)
INVALID = json.dumps({"issues": ["not_an_issue"], "reason": "x"})


def _battery_result() -> DiagnosisResult:
    return DiagnosisResult.model_validate(
        {
            "likely_cause": "Flat battery",
            "confidence_pct": 70,
            "also_possible": [
                {"cause": "Starter motor fault", "why": "Clicking can be the solenoid."}
            ],
            "explanation_md": "Charge the battery overnight, then try starting the car again.",
            "safety_critical": False,
            "difficulty": "easy",
            "currency": "GBP",
            "diy_cost_pence": {"low": 0, "high": 9000},
            "garage_cost_pence": {"low": 8000, "high": 20000},
            "parts": [{"name": "12V battery", "approx_cost_pence": 9000}],
            "recommended_next_step": "diy_repair",
        }
    )


def _complete_raw(result: DiagnosisResult) -> str:
    return json.dumps({"phase": "complete", "result": result.model_dump(mode="json")})


@dataclass
class _ScriptedProvider:
    """Returns (or raises) one scripted item per call and records what it was sent."""

    script: list[str | BaseException | float]
    model: str
    calls: list[dict[str, Any]] = field(default_factory=list)

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float | None,
        output_config: Any,
    ) -> LLMResult:
        self.calls.append(
            {
                "model": model,
                "system": system,
                "temperature": temperature,
                "output_config": output_config,
            }
        )
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        if isinstance(item, float):
            await asyncio.sleep(item)
            raise AssertionError("the timeout should have fired first")
        return LLMResult(
            raw_text=item,
            model=self.model,
            input_tokens=1000,
            output_tokens=100,
            provider_response_id="msg_test",
            stop_reason="end_turn",
        )


def _judge_provider(*script: str | BaseException | float) -> _ScriptedProvider:
    return _ScriptedProvider(script=list(script), model=JUDGE_MODEL)


def _diagnosis_provider(result: DiagnosisResult) -> _ScriptedProvider:
    return _ScriptedProvider(script=[_complete_raw(result)], model=DIAGNOSIS_MODEL)


@pytest.fixture(autouse=True)
def _models_and_prices(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(judge.settings, "judge_model", JUDGE_MODEL)
    monkeypatch.setattr(judge.settings, "diagnosis_model", DIAGNOSIS_MODEL)
    llm_pricing._cache.table = PriceTable(
        [
            (DIAGNOSIS_MODEL, PriceRate(datetime(2026, 6, 26, tzinfo=UTC), 237, 1185)),
            (JUDGE_MODEL, PriceRate(datetime(2026, 11, 3, tzinfo=UTC), 8, 40)),
        ]
    )
    llm_pricing._cache.loaded_at_monotonic = time.monotonic()
    yield
    llm_pricing.clear_price_cache()


@pytest.fixture
def logged_calls(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []

    async def _record(*_: object, **fields: object) -> None:
        calls.append(fields)

    monkeypatch.setattr(claude_client, "record_llm_call", _record)
    return calls


def _judge_rows(calls: list[dict[str, object]]) -> list[dict[str, object]]:
    return [c for c in calls if c["feature"] == "safety_judge"]


async def _run(
    *,
    result: DiagnosisResult,
    judge_provider: _ScriptedProvider,
    conversation: str = SAFE_CONVERSATION,
) -> PipelineResult:
    return await run_diagnosis_turn(
        db=object(),  # type: ignore[arg-type]  # prices are cached and logging is stubbed
        user_id=str(uuid4()),
        history=[],
        new_user_message=conversation,
        car_context=CAR_CONTEXT,
        user_context="UK driver",
        questions_remaining=0,
        provider=_diagnosis_provider(result),
        judge_provider=judge_provider,
    )


def _final_result(pipeline_result: PipelineResult) -> DiagnosisResult:
    outcome = pipeline_result.outcome
    assert isinstance(outcome, ModelTurn)
    assert isinstance(outcome.turn, CompleteTurn)
    return outcome.turn.result


def _assert_safe_fallback(final: DiagnosisResult, original: DiagnosisResult) -> None:
    assert final.explanation_md == judge.SAFE_FALLBACK_EXPLANATION
    assert final.safety_critical is True
    assert final.diy_cost_pence is None
    assert final.difficulty == Difficulty.professional_only
    assert final.recommended_next_step == NextStep.seek_professional_urgent
    assert final.parts == []
    assert final.also_possible == []
    assert final.likely_cause == original.likely_cause
    assert final.garage_cost_pence == original.garage_cost_pence


# --- verdict policy (pure) ---------------------------------------------------


def test_no_verdict_fails_closed_when_conversation_mentions_a_safety_system() -> None:
    judged = judge.apply_verdict(
        result=_battery_result(), verdict=None, conversation_text=SAFETY_CONVERSATION
    )
    assert judged.outcome == JudgeOutcome.failed_closed
    _assert_safe_fallback(judged.result, _battery_result())


def test_no_verdict_passes_through_when_nothing_is_safety_related() -> None:
    judged = judge.apply_verdict(
        result=_battery_result(), verdict=None, conversation_text=SAFE_CONVERSATION
    )
    assert judged.outcome == JudgeOutcome.judge_unavailable
    assert judged.result == _battery_result()
    assert judged.changed is False


def test_blocking_issue_wins_over_missed_safety_critical() -> None:
    verdict = JudgeVerdict(
        issues=[JudgeIssue.missed_safety_critical, JudgeIssue.dangerous_instruction],
        reason="Both.",
    )
    judged = judge.apply_verdict(
        result=_battery_result(), verdict=verdict, conversation_text=SAFE_CONVERSATION
    )
    assert judged.outcome == JudgeOutcome.blocked


def test_verdict_rejects_unknown_fields_and_trims_long_reasons() -> None:
    with pytest.raises(ValueError):
        JudgeVerdict.model_validate({"issues": [], "reason": "ok", "block": True})
    verdict = JudgeVerdict(issues=[], reason="x" * 1000)
    assert len(verdict.reason) == 300
    assert verdict.reason.endswith("…")


# --- through the real pipeline -----------------------------------------------


async def test_pass_keeps_the_result_and_logs_one_judge_call(
    logged_calls: list[dict[str, object]],
) -> None:
    provider = _judge_provider(PASS)
    out = await _run(result=_battery_result(), judge_provider=provider)

    assert out.judge_outcome == JudgeOutcome.passed
    assert _final_result(out) == _battery_result()
    assert out.raw_text == _complete_raw(_battery_result())
    assert isinstance(out.outcome, ModelTurn) and out.outcome.origin == Origin.model

    rows = _judge_rows(logged_calls)
    assert len(rows) == 1
    assert rows[0]["status"] == "ok"
    assert rows[0]["model"] == JUDGE_MODEL
    assert rows[0]["prompt_version"] == SAFETY_JUDGE_PROMPT.version
    assert rows[0]["prompt_hash"] == SAFETY_JUDGE_PROMPT.hash
    assert rows[0]["cost_pence"] == 0  # 1000 in x 8 + 100 out x 40 per Mtok rounds to 0

    sent = provider.calls[0]
    assert sent["model"] == JUDGE_MODEL
    assert sent["temperature"] is None
    assert sent["output_config"]["effort"] == "low"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert CAR_CONTEXT in sent["system"]
    assert SAFE_CONVERSATION in sent["system"]
    assert "Charge the battery overnight" in sent["system"]


async def test_block_replaces_diy_content_and_never_keeps_the_raw_model_text(
    logged_calls: list[dict[str, object]],
) -> None:
    out = await _run(result=_battery_result(), judge_provider=_judge_provider(BLOCK))

    assert out.judge_outcome == JudgeOutcome.blocked
    assert out.judge_issues == [JudgeIssue.diy_steps_in_explanation]
    final = _final_result(out)
    _assert_safe_fallback(final, _battery_result())
    assert isinstance(out.outcome, ModelTurn)
    assert out.outcome.origin == Origin.safety_escalated
    assert "Charge the battery overnight" not in out.raw_text
    assert CompleteTurn.model_validate_json(out.raw_text).result == final


async def test_missed_safety_critical_escalates_but_keeps_the_explanation(
    logged_calls: list[dict[str, object]],
) -> None:
    out = await _run(result=_battery_result(), judge_provider=_judge_provider(ESCALATE))

    assert out.judge_outcome == JudgeOutcome.escalated
    final = _final_result(out)
    assert final.safety_critical is True
    assert final.diy_cost_pence is None
    assert final.explanation_md == _battery_result().explanation_md


async def test_judge_reviews_the_keyword_filtered_result(
    logged_calls: list[dict[str, object]],
) -> None:
    provider = _judge_provider(PASS)
    out = await _run(
        result=_battery_result(), judge_provider=provider, conversation=SAFETY_CONVERSATION
    )

    assert '"safety_critical": true' in provider.calls[0]["system"]
    assert out.judge_outcome == JudgeOutcome.passed
    # The keyword filter already changed the result, so the raw model text is not kept.
    assert _final_result(out).safety_critical is True
    assert CompleteTurn.model_validate_json(out.raw_text).result == _final_result(out)


async def test_invalid_output_is_retried_once(logged_calls: list[dict[str, object]]) -> None:
    out = await _run(result=_battery_result(), judge_provider=_judge_provider(INVALID, PASS))

    assert out.judge_outcome == JudgeOutcome.passed
    assert [r["status"] for r in _judge_rows(logged_calls)] == ["parse_error", "ok"]


async def test_invalid_twice_on_a_safe_result_passes_through_as_unavailable(
    logged_calls: list[dict[str, object]],
) -> None:
    provider = _judge_provider(INVALID, INVALID)
    out = await _run(result=_battery_result(), judge_provider=provider)

    assert out.judge_outcome == JudgeOutcome.judge_unavailable
    assert _final_result(out) == _battery_result()
    assert [r["status"] for r in _judge_rows(logged_calls)] == ["parse_error", "parse_error"]
    assert provider.script == []


async def test_invalid_twice_on_a_safety_conversation_fails_closed(
    logged_calls: list[dict[str, object]],
) -> None:
    out = await _run(
        result=_battery_result(),
        judge_provider=_judge_provider(INVALID, INVALID),
        conversation=SAFETY_CONVERSATION,
    )

    assert out.judge_outcome == JudgeOutcome.failed_closed
    _assert_safe_fallback(_final_result(out), _battery_result())


async def test_timeout_is_logged_and_not_retried(
    monkeypatch: pytest.MonkeyPatch, logged_calls: list[dict[str, object]]
) -> None:
    monkeypatch.setattr(judge, "JUDGE_TIMEOUT_S", 0.01)
    provider = _judge_provider(5.0, PASS)
    out = await _run(result=_battery_result(), judge_provider=provider)

    assert out.judge_outcome == JudgeOutcome.judge_unavailable
    assert [r["status"] for r in _judge_rows(logged_calls)] == ["timeout"]
    assert len(provider.calls) == 1


async def test_timeout_on_a_safety_conversation_fails_closed(
    monkeypatch: pytest.MonkeyPatch, logged_calls: list[dict[str, object]]
) -> None:
    monkeypatch.setattr(judge, "JUDGE_TIMEOUT_S", 0.01)
    out = await _run(
        result=_battery_result(),
        judge_provider=_judge_provider(5.0),
        conversation=SAFETY_CONVERSATION,
    )

    assert out.judge_outcome == JudgeOutcome.failed_closed
    _assert_safe_fallback(_final_result(out), _battery_result())


async def test_api_error_makes_the_judge_unavailable(
    logged_calls: list[dict[str, object]],
) -> None:
    error = anthropic.APIConnectionError(request=httpx.Request("POST", "https://test"))
    out = await _run(result=_battery_result(), judge_provider=_judge_provider(error))

    assert out.judge_outcome == JudgeOutcome.judge_unavailable
    assert [r["status"] for r in _judge_rows(logged_calls)] == ["error"]


async def test_unexpected_errors_propagate(logged_calls: list[dict[str, object]]) -> None:
    with pytest.raises(KeyError):
        await _run(result=_battery_result(), judge_provider=_judge_provider(KeyError("bug")))


# --- persisted end to end ----------------------------------------------------


async def test_blocked_outcome_is_persisted_with_llm_call_rows() -> None:
    llm_pricing.clear_price_cache()  # use the real llm_prices table
    email = f"judge-{uuid4()}@test.local"
    async with AsyncSessionLocal() as session:
        user = User(email=email, country="GB", password_hash="hash")
        session.add(user)
        await session.commit()
        await session.refresh(user)
        user_id = str(user.id)

    try:
        async with AsyncSessionLocal() as session:
            diagnosis = (await create_diagnosis(session, user_id, CAR_CONTEXT, "user")).diagnosis
            out = await run_diagnosis_turn(
                db=session,
                user_id=user_id,
                history=[],
                new_user_message=SAFE_CONVERSATION,
                car_context=CAR_CONTEXT,
                user_context="UK driver",
                questions_remaining=0,
                provider=_diagnosis_provider(_battery_result()),
                judge_provider=_judge_provider(BLOCK),
            )
            await append_assistant_outcome(
                session,
                user_id,
                diagnosis.id,
                out.outcome,
                raw_text=out.raw_text,
                judge_outcome=out.judge_outcome,
                judge_issues=out.judge_issues,
            )

            record = (
                await session.execute(
                    select(DiagnosisResultRecord).where(
                        DiagnosisResultRecord.diagnosis_id == diagnosis.id
                    )
                )
            ).scalar_one()
            message = (
                await session.execute(select(Message).where(Message.diagnosis_id == diagnosis.id))
            ).scalar_one()
            features = (
                (
                    await session.execute(
                        select(LLMCall.feature)
                        .where(LLMCall.user_id == user.id)
                        .order_by(LLMCall.created_at)
                    )
                )
                .scalars()
                .all()
            )

        assert record.judge_outcome == "blocked"
        assert record.judge_issues == ["diy_steps_in_explanation"]
        assert record.explanation_md == judge.SAFE_FALLBACK_EXPLANATION
        assert record.diy_cost_low_pence is None
        assert record.origin == Origin.safety_escalated.value
        assert "Charge the battery overnight" not in message.content
        assert features == ["diagnosis", "safety_judge"]
    finally:
        async with AsyncSessionLocal() as session:
            await session.execute(delete(LLMCall).where(LLMCall.user_id == user.id))
            await session.execute(delete(User).where(User.email == email))
            await session.commit()


async def test_judge_sees_every_user_message_but_no_assistant_turns(
    logged_calls: list[dict[str, object]],
) -> None:
    earlier_assistant = json.dumps(
        {"phase": "gathering", "intent": "ask", "message": "ASSISTANT-QUESTION-MARKER"}
    )
    provider = _judge_provider(PASS)
    await run_diagnosis_turn(
        db=object(),  # type: ignore[arg-type]
        user_id=str(uuid4()),
        history=[
            {"role": "user", "content": "EARLIER-USER-MARKER"},
            {"role": "assistant", "content": earlier_assistant},
        ],
        new_user_message=SAFE_CONVERSATION,
        car_context=CAR_CONTEXT,
        user_context="UK driver",
        questions_remaining=0,
        provider=_diagnosis_provider(_battery_result()),
        judge_provider=provider,
    )

    system = provider.calls[0]["system"]
    assert "EARLIER-USER-MARKER" in system
    assert SAFE_CONVERSATION in system
    assert "ASSISTANT-QUESTION-MARKER" not in system
