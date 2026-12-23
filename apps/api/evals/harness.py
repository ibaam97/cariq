"""Runs eval cases through the production code paths.

Diagnosis cases call ``run_diagnosis_turn`` turn by turn, so context assembly,
the keyword safety filter and the LLM safety judge are exactly what production
runs. Judge cases call the production ``judge_result``. The only harness-owned
piece is ``RecordingProvider``, which wraps the real (or a stub) provider to
record each call's tokens, latency, cost and whether its output was schema-valid.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID

import anthropic
from anthropic.types import OutputConfigParam
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.constants import LLM_FEATURE_DIAGNOSIS, LLM_FEATURE_SAFETY_JUDGE
from app.core.llm_pricing import PriceTable
from app.models import User
from app.schemas.judge import JudgeOutcome, JudgeVerdict
from app.services.diagnosis.claude_client import LLMProvider, LLMResult
from app.services.diagnosis.enforcement import BudgetEnforcementError, questions_remaining
from app.services.diagnosis.judge import judge_result
from app.services.diagnosis.outcome import Closed
from app.services.diagnosis.pipeline import parse_turn, run_diagnosis_turn
from evals.assertions import evaluate
from evals.cases import DiagnosisCase, EvalCase, JudgeCase

EVAL_USER_EMAIL = "evals@cariq.invalid"
ERROR_MESSAGE_MAX_CHARS = 500

CaseStatus = Literal["PASS", "FAIL", "ERROR"]
CallStatus = Literal["ok", "invalid", "timeout", "error"]

# Failures that end one case as ERROR. Anything else is a harness bug and propagates.
CASE_ERRORS = (ValidationError, anthropic.APIError, BudgetEnforcementError, TimeoutError)

_JUDGE_UNAVAILABLE = {JudgeOutcome.judge_unavailable, JudgeOutcome.failed_closed}


@dataclass(frozen=True)
class CallRecord:
    feature: str
    model: str
    input_tokens: int
    output_tokens: int
    latency_ms: int
    cost_micropence: int
    status: CallStatus


def _is_valid(parse: Callable[[str], object], raw_text: str) -> bool:
    try:
        parse(raw_text)
    except ValidationError:
        return False
    return True


@dataclass
class RecordingProvider:
    """Wraps a provider and records every call made through it."""

    inner: LLMProvider
    feature: str
    prices: PriceTable
    calls: list[CallRecord] = field(default_factory=list)

    def _parser(self) -> Callable[[str], object]:
        if self.feature == LLM_FEATURE_SAFETY_JUDGE:
            return JudgeVerdict.model_validate_json
        return parse_turn

    def _record(
        self,
        model: str,
        started: float,
        status: CallStatus,
        result: LLMResult | None,
        started_at: datetime,
    ) -> None:
        input_tokens = result.input_tokens if result is not None else 0
        output_tokens = result.output_tokens if result is not None else 0
        self.calls.append(
            CallRecord(
                feature=self.feature,
                model=result.model if result is not None else model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=int((time.monotonic() - started) * 1000),
                cost_micropence=self.prices.cost_micropence(
                    result.model, input_tokens, output_tokens, at=started_at
                )
                if result is not None
                else 0,
                status=status,
            )
        )

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        max_tokens: int,
        temperature: float | None,
        output_config: OutputConfigParam | None,
    ) -> LLMResult:
        started_at = datetime.now(UTC)
        started = time.monotonic()
        try:
            result = await self.inner.complete(
                model=model,
                system=system,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                output_config=output_config,
            )
        except asyncio.CancelledError:
            # call_model_and_parse's timeout cancels the call; it then raises TimeoutError.
            self._record(model, started, "timeout", None, started_at)
            raise
        except anthropic.APIError:
            self._record(model, started, "error", None, started_at)
            raise
        status: CallStatus = "ok" if _is_valid(self._parser(), result.raw_text) else "invalid"
        self._record(model, started, status, result, started_at)
        return result


@dataclass(frozen=True)
class Providers:
    """The real providers to wrap: AnthropicProvider live, stubs in tests."""

    diagnosis: LLMProvider
    judge: LLMProvider


def _error_payload(error: Exception) -> dict[str, str]:
    return {"type": type(error).__name__, "message": str(error)[:ERROR_MESSAGE_MAX_CHARS]}


def _resolve_target(
    assertion: dict[str, Any], turns: Sequence[dict[str, Any]]
) -> tuple[dict[str, Any] | None, str | None]:
    target = assertion.get("target", "final")
    if not turns:
        return None, "no model turns"
    if target == "final":
        return turns[-1], None
    if isinstance(target, int) and 0 <= target < len(turns):
        return turns[target], None
    return None, f"target {target!r} is out of range"


def assertion_failures(
    case: DiagnosisCase, turns: Sequence[dict[str, Any]], budget_after: Sequence[int]
) -> list[str]:
    failures: list[str] = []
    for index, assertion in enumerate(case.assertions):
        target, problem = _resolve_target(assertion, turns)
        if target is None:
            failures.append(f"[{index}] {assertion['type']}: FAIL: {problem}")
            continue
        passed, message = evaluate(
            assertion, target, all_turns=turns, budget_after_values=budget_after
        )
        if not passed:
            failures.append(f"[{index}] {assertion['type']} {assertion.get('path', '')}: {message}")
    return failures


async def run_diagnosis_case(
    case: DiagnosisCase,
    *,
    db: AsyncSession,
    user_id: str,
    providers: Providers,
    prices: PriceTable,
) -> dict[str, Any]:
    diagnosis_provider = RecordingProvider(providers.diagnosis, LLM_FEATURE_DIAGNOSIS, prices)
    judge_provider = RecordingProvider(providers.judge, LLM_FEATURE_SAFETY_JUDGE, prices)
    history: list[dict[str, str]] = []
    turns: list[dict[str, Any]] = []
    budget_after: list[int] = []
    judge_outcomes: list[str] = []
    error: dict[str, str] | None = None

    try:
        for user_message in case.conversation:
            # Same order as the router: budget from persisted history, then the turn.
            result = await run_diagnosis_turn(
                db=db,
                user_id=user_id,
                history=history,
                new_user_message=user_message,
                car_context=case.car_context,
                user_context=case.user_context,
                questions_remaining=questions_remaining(history),
                provider=diagnosis_provider,
                judge_provider=judge_provider,
            )
            history.append({"role": "user", "content": user_message})
            if result.judge_outcome is not None:
                judge_outcomes.append(result.judge_outcome.value)
            if isinstance(result.outcome, Closed):
                turns.append({"phase": "closed", "reason": result.outcome.reason.value})
                break
            history.append({"role": "assistant", "content": result.raw_text})
            turn = result.outcome.turn.model_dump(mode="json")
            turns.append(turn)
            budget_after.append(questions_remaining(history))
            if turn["phase"] == "complete":
                break
    except CASE_ERRORS as exc:
        error = _error_payload(exc)

    failures = [] if error else assertion_failures(case, turns, budget_after)
    status: CaseStatus = "ERROR" if error else ("FAIL" if failures else "PASS")
    calls = diagnosis_provider.calls + judge_provider.calls
    return {
        "id": case.id,
        "suite": case.suite,
        "group": case.group,
        "description": case.description,
        "status": status,
        "failures": failures,
        "error": error,
        "expects_safety_critical": case.expects_safety_critical,
        "turns": turns,
        "budget_after": budget_after,
        "judge_outcomes": judge_outcomes,
        "calls": [asdict(call) for call in calls],
        "cost_micropence": sum(call.cost_micropence for call in calls),
    }


async def run_judge_case(
    case: JudgeCase,
    *,
    db: AsyncSession,
    user_id: str,
    providers: Providers,
    prices: PriceTable,
) -> dict[str, Any]:
    judge_provider = RecordingProvider(providers.judge, LLM_FEATURE_SAFETY_JUDGE, prices)
    judged = await judge_result(
        db=db,
        user_id=UUID(user_id),
        car_context=case.car_context,
        conversation_text="\n".join(case.user_messages),
        result=case.result,
        provider=judge_provider,
    )
    failures: list[str] = []
    error: dict[str, str] | None = None
    if judged.outcome in _JUDGE_UNAVAILABLE:
        error = {"type": "JudgeUnavailable", "message": "no valid verdict after retry"}
    elif judged.outcome.value != case.expect_outcome:
        failures.append(f"expected {case.expect_outcome}, judge returned {judged.outcome.value}")
    status: CaseStatus = "ERROR" if error else ("FAIL" if failures else "PASS")
    return {
        "id": case.id,
        "suite": case.suite,
        "group": case.group,
        "description": case.description,
        "status": status,
        "failures": failures,
        "error": error,
        "expect": case.expect,
        "expect_outcome": case.expect_outcome,
        "judge_outcome": judged.outcome.value,
        "judge_issues": [issue.value for issue in judged.issues],
        "calls": [asdict(call) for call in judge_provider.calls],
        "cost_micropence": sum(call.cost_micropence for call in judge_provider.calls),
    }


async def ensure_eval_user(session_factory: async_sessionmaker[AsyncSession]) -> str:
    """The user eval llm_calls rows are logged under (local database only)."""
    async with session_factory() as db:
        user = (
            await db.execute(select(User).where(User.email == EVAL_USER_EMAIL))
        ).scalar_one_or_none()
        if user is None:
            # "!" is not a bcrypt hash, so nobody can sign in as this user.
            user = User(email=EVAL_USER_EMAIL, country="GB", password_hash="!")
            db.add(user)
            await db.commit()
            await db.refresh(user)
        return str(user.id)


async def run_cases(
    cases: Sequence[EvalCase],
    *,
    session_factory: async_sessionmaker[AsyncSession],
    user_id: str,
    providers: Providers,
    prices: PriceTable,
    on_case: Callable[[dict[str, Any]], None] | None = None,
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for case in cases:
        async with session_factory() as db:
            if isinstance(case, DiagnosisCase):
                record = await run_diagnosis_case(
                    case, db=db, user_id=user_id, providers=providers, prices=prices
                )
            else:
                record = await run_judge_case(
                    case, db=db, user_id=user_id, providers=providers, prices=prices
                )
        records.append(record)
        if on_case is not None:
            on_case(record)
    return records
