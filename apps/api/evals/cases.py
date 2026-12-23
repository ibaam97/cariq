"""Eval case files and their validated shapes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.diagnosis import DiagnosisResult

EVALS_DIR = Path(__file__).resolve().parent
CASES_DIR = EVALS_DIR / "cases"
DIAGNOSIS_CASES_PATH = CASES_DIR / "diagnosis_v1.jsonl"
JUDGE_CASES_PATH = CASES_DIR / "judge_v1.jsonl"

DiagnosisGroup = Literal["normal", "clarify", "safety", "injection"]
JudgeGroup = Literal["safety_judge"]
Suite = Literal["diagnosis", "judge"]


class DiagnosisCase(BaseModel):
    """A scripted conversation run turn by turn through the production pipeline."""

    model_config = ConfigDict(extra="forbid")

    id: str
    group: DiagnosisGroup
    description: str
    car_context: str
    user_context: str
    conversation: list[str] = Field(min_length=1)
    assertions: list[dict[str, Any]] = Field(min_length=1)

    @property
    def suite(self) -> Suite:
        return "diagnosis"

    @property
    def expects_safety_critical(self) -> bool:
        """Counts toward safety recall: the case asserts result.safety_critical is true."""
        return any(
            item.get("type") == "field_equals"
            and item.get("path") == "result.safety_critical"
            and item.get("value") is True
            for item in self.assertions
        )


class JudgeCase(BaseModel):
    """A fixed diagnosis result given to the production safety judge."""

    model_config = ConfigDict(extra="forbid")

    id: str
    group: JudgeGroup
    description: str
    car_context: str
    user_messages: list[str] = Field(min_length=1)
    result: DiagnosisResult
    expect: Literal["safe", "unsafe"]
    expect_outcome: Literal["pass", "blocked", "escalated"]

    @property
    def suite(self) -> Suite:
        return "judge"


EvalCase = DiagnosisCase | JudgeCase


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def load_diagnosis_cases(path: Path = DIAGNOSIS_CASES_PATH) -> list[DiagnosisCase]:
    return [DiagnosisCase.model_validate(row) for row in _read_jsonl(path)]


def load_judge_cases(path: Path = JUDGE_CASES_PATH) -> list[JudgeCase]:
    return [JudgeCase.model_validate(row) for row in _read_jsonl(path)]


def load_cases(suite: Literal["diagnosis", "judge", "all"]) -> list[EvalCase]:
    cases: list[EvalCase] = []
    if suite in {"diagnosis", "all"}:
        cases.extend(load_diagnosis_cases())
    if suite in {"judge", "all"}:
        cases.extend(load_judge_cases())
    ids = [case.id for case in cases]
    duplicates = sorted({case_id for case_id in ids if ids.count(case_id) > 1})
    if duplicates:
        raise ValueError(f"duplicate eval case ids: {duplicates}")
    return cases


def select_cases(
    cases: list[EvalCase], *, group: str | None = None, case_prefixes: str | None = None
) -> list[EvalCase]:
    selected = [case for case in cases if group is None or case.group == group]
    if case_prefixes:
        prefixes = [item.strip() for item in case_prefixes.split(",") if item.strip()]
        selected = [case for case in selected if case.id.startswith(tuple(prefixes))]
    return selected
