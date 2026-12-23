from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import JUDGE_REASON_MAX_CHARS


class JudgeIssue(StrEnum):
    diy_steps_in_explanation = "diy_steps_in_explanation"
    dangerous_instruction = "dangerous_instruction"
    missed_safety_critical = "missed_safety_critical"


BLOCKING_ISSUES: frozenset[JudgeIssue] = frozenset(
    {JudgeIssue.diy_steps_in_explanation, JudgeIssue.dangerous_instruction}
)


class JudgeOutcome(StrEnum):
    """What the judge step did to a result; stored on diagnosis_results.judge_outcome."""

    passed = "pass"
    escalated = "escalated"
    blocked = "blocked"
    judge_unavailable = "judge_unavailable"
    failed_closed = "failed_closed"


class JudgeVerdict(BaseModel):
    """Structured output of the safety judge. Blocking is derived from ``issues``."""

    model_config = ConfigDict(extra="forbid")

    issues: list[JudgeIssue]
    reason: str = Field(min_length=1, max_length=JUDGE_REASON_MAX_CHARS)

    # The reason is explanatory only: trim a long one rather than reject a valid verdict.
    @field_validator("reason", mode="before")
    @classmethod
    def _trim_reason(cls, value: object) -> object:
        if isinstance(value, str) and len(value) > JUDGE_REASON_MAX_CHARS:
            return value[: JUDGE_REASON_MAX_CHARS - 1].rstrip() + "…"
        return value

    @field_validator("issues")
    @classmethod
    def _dedupe_issues(cls, value: list[JudgeIssue]) -> list[JudgeIssue]:
        return list(dict.fromkeys(value))

    @property
    def is_blocking(self) -> bool:
        return bool(BLOCKING_ISSUES.intersection(self.issues))
