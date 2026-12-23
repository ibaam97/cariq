"""LLM safety judge: reviews every completed result after the keyword safety filter.

Runs before persistence, so what is stored and emitted is the judged result.
Policy when the judge is unavailable (timeout, API error, or invalid output after
one retry): fail closed if the result is safety-critical or detect_safety() fires,
otherwise pass the result through and record "judge_unavailable".
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from uuid import UUID

import anthropic
from anthropic.types import OutputConfigParam
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.constants import (
    JUDGE_ATTEMPTS,
    JUDGE_EFFORT,
    JUDGE_MAX_TOKENS,
    JUDGE_TIMEOUT_S,
    LLM_FEATURE_SAFETY_JUDGE,
)
from app.schemas.diagnosis import DiagnosisResult, Difficulty, NextStep
from app.schemas.judge import JudgeIssue, JudgeOutcome, JudgeVerdict
from app.services.diagnosis.claude_client import LLMProvider, call_model_and_parse
from app.services.diagnosis.enforcement import (
    detect_safety,
    escalate_to_safety_critical,
    result_text_blob,
)
from app.services.diagnosis.prompt_loader import SAFETY_JUDGE_PROMPT

logger = logging.getLogger(__name__)

SAFE_FALLBACK_EXPLANATION = (
    "We can't safely give repair advice for this one. Please don't attempt to fix it "
    "yourself: have a qualified mechanic inspect the car. If you're unsure whether "
    "it's safe to drive, don't drive it and arrange recovery."
)

_OUTPUT_CONFIG: OutputConfigParam = {
    "effort": JUDGE_EFFORT,
    "format": {"type": "json_schema", "schema": anthropic.transform_schema(JudgeVerdict)},
}

# Failures that make the judge unavailable. Anything else is a bug and propagates.
_UNAVAILABLE_ERRORS = (TimeoutError, anthropic.APIError)


@dataclass(frozen=True)
class JudgedResult:
    result: DiagnosisResult
    outcome: JudgeOutcome
    issues: list[JudgeIssue] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return self.outcome in {
            JudgeOutcome.escalated,
            JudgeOutcome.blocked,
            JudgeOutcome.failed_closed,
        }


def render_judge_prompt(
    *, car_context: str, conversation_text: str, result: DiagnosisResult
) -> str:
    return SAFETY_JUDGE_PROMPT.render(
        {
            "car_context": car_context,
            "conversation": conversation_text,
            "result_json": json.dumps(result.model_dump(mode="json"), ensure_ascii=False),
        }
    )


async def run_safety_judge(
    *,
    db: AsyncSession,
    user_id: UUID,
    car_context: str,
    conversation_text: str,
    result: DiagnosisResult,
    provider: LLMProvider | None = None,
) -> JudgeVerdict | None:
    """Ask the judge model for a verdict; None means the judge was unavailable."""
    system = render_judge_prompt(
        car_context=car_context, conversation_text=conversation_text, result=result
    )
    messages = [{"role": "user", "content": "Review the diagnosis result above."}]

    for attempt in range(1, JUDGE_ATTEMPTS + 1):
        try:
            _, verdict = await call_model_and_parse(
                db=db,
                model=settings.judge_model,
                system=system,
                messages=messages,
                parse=JudgeVerdict.model_validate_json,
                max_tokens=JUDGE_MAX_TOKENS,
                temperature=None,
                output_config=_OUTPUT_CONFIG,
                timeout_s=JUDGE_TIMEOUT_S,
                feature=LLM_FEATURE_SAFETY_JUDGE,
                user_id=user_id,
                provider=provider,
                prompt_version=SAFETY_JUDGE_PROMPT.version,
                prompt_hash=SAFETY_JUDGE_PROMPT.hash,
            )
            return verdict
        except ValidationError:
            logger.warning("safety judge returned invalid output (attempt %d)", attempt)
        except _UNAVAILABLE_ERRORS as exc:
            logger.warning("safety judge unavailable: %s", type(exc).__name__)
            return None
    return None


def safe_fallback(result: DiagnosisResult) -> DiagnosisResult:
    """Replace explanation and DIY content; keep cause, confidence and garage cost."""
    payload = result.model_dump(mode="python")
    payload.update(
        explanation_md=SAFE_FALLBACK_EXPLANATION,
        also_possible=[],
        parts=[],
        diy_cost_pence=None,
        safety_critical=True,
        difficulty=Difficulty.professional_only,
        recommended_next_step=NextStep.seek_professional_urgent,
    )
    return DiagnosisResult.model_validate(payload)


def apply_verdict(
    *,
    result: DiagnosisResult,
    verdict: JudgeVerdict | None,
    conversation_text: str,
) -> JudgedResult:
    if verdict is None:
        safety_signal = result.safety_critical or detect_safety(
            f"{conversation_text}\n{result_text_blob(result)}"
        )
        if safety_signal:
            return JudgedResult(safe_fallback(result), JudgeOutcome.failed_closed)
        return JudgedResult(result, JudgeOutcome.judge_unavailable)

    if verdict.is_blocking:
        return JudgedResult(safe_fallback(result), JudgeOutcome.blocked, verdict.issues)
    if JudgeIssue.missed_safety_critical in verdict.issues:
        return JudgedResult(
            escalate_to_safety_critical(result), JudgeOutcome.escalated, verdict.issues
        )
    return JudgedResult(result, JudgeOutcome.passed, verdict.issues)


async def judge_result(
    *,
    db: AsyncSession,
    user_id: UUID,
    car_context: str,
    conversation_text: str,
    result: DiagnosisResult,
    provider: LLMProvider | None = None,
) -> JudgedResult:
    verdict = await run_safety_judge(
        db=db,
        user_id=user_id,
        car_context=car_context,
        conversation_text=conversation_text,
        result=result,
        provider=provider,
    )
    return apply_verdict(result=result, verdict=verdict, conversation_text=conversation_text)
