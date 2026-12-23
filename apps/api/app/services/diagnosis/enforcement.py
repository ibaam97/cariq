from __future__ import annotations

import json
from typing import Any

from pydantic import TypeAdapter

from app.schemas.diagnosis import (
    DiagnosisResult,
    DiagnosisTurn,
    Difficulty,
    GatheringTurn,
    Intent,
    NextStep,
)

MAX_QUESTIONS = 4
MAX_CONSECUTIVE_REDIRECTS = 3

SAFETY_KEYWORDS: dict[str, list[str]] = {
    "brakes": ["brake", "braking", "caliper", "rotor", "disc", "pad", "abs"],
    "steering": ["steering", "power steering", "rack", "tie rod", "track rod"],
    "tyres": ["tyre", "tires", "tread", "blowout", "puncture", "sidewall"],
    "airbags_srs": ["airbag", "srs", "restraint system", "occupant restraint"],
    "seatbelts_restraints": ["seatbelt", "seat belt", "pretensioner", "restraint"],
    "structural_chassis_suspension": [
        "chassis",
        "frame damage",
        "structural",
        "subframe",
        "suspension arm",
        "control arm",
        "ball joint",
    ],
    "fuel_system_leaks": ["fuel leak", "petrol leak", "gas leak", "diesel leak", "fuel line"],
}


class BudgetEnforcementError(RuntimeError):
    pass


_TURN_ADAPTER: TypeAdapter[DiagnosisTurn] = TypeAdapter(DiagnosisTurn)


def _parse_diagnosis_turn(content: Any) -> DiagnosisTurn | None:
    if not isinstance(content, str):
        return None
    try:
        raw = json.loads(content)
    except json.JSONDecodeError:
        return None

    try:
        turn = _TURN_ADAPTER.validate_python(raw)
        return turn
    except Exception:
        return None


def _is_assistant_turn(entry: dict[str, Any]) -> bool:
    return entry.get("role") == "assistant"


def count_asked(history: list[dict[str, str]]) -> int:
    asked = 0
    for item in history:
        if not _is_assistant_turn(item):
            continue
        parsed = _parse_diagnosis_turn(item.get("content"))
        if (
            isinstance(parsed, GatheringTurn)
            and parsed.phase == "gathering"
            and parsed.intent == Intent.ask
        ):
            asked += 1
    return asked


def questions_remaining(history: list[dict[str, str]]) -> int:
    return max(0, MAX_QUESTIONS - count_asked(history))


def must_force_commit(turn: DiagnosisTurn, questions_remaining: int) -> bool:
    return (
        questions_remaining == 0
        and isinstance(turn, GatheringTurn)
        and turn.phase == "gathering"
        and turn.intent == Intent.ask
    )


def detect_safety(text: str) -> bool:
    haystack = text.lower()
    return any(keyword in haystack for keywords in SAFETY_KEYWORDS.values() for keyword in keywords)


def result_text_blob(result: DiagnosisResult) -> str:
    also_possible_text = " ".join(f"{item.cause} {item.why}" for item in result.also_possible)
    parts_text = " ".join(part.name for part in result.parts)
    return " ".join([
        result.likely_cause,
        result.explanation_md,
        also_possible_text,
        parts_text,
    ])


def apply_safety_filter(
    result: DiagnosisResult,
    conversation_text: str,
) -> tuple[DiagnosisResult, bool]:
    if result.safety_critical:
        return result, False

    if not detect_safety(f"{conversation_text}\n{result_text_blob(result)}"):
        return result, False

    return escalate_to_safety_critical(result), True


def escalate_to_safety_critical(result: DiagnosisResult) -> DiagnosisResult:
    """Force the safety-critical shape: professional only, no DIY cost, urgent next step."""
    payload: dict[str, Any] = result.model_dump(mode="python")
    payload["safety_critical"] = True
    payload["difficulty"] = Difficulty.professional_only
    payload["diy_cost_pence"] = None
    payload["recommended_next_step"] = NextStep.seek_professional_urgent
    return DiagnosisResult.model_validate(payload)


def consecutive_redirects(history: list[dict[str, Any]]) -> int:
    streak = 0
    for item in reversed(history):
        if not _is_assistant_turn(item):
            continue

        parsed = _parse_diagnosis_turn(item.get("content"))
        if parsed is None:
            break

        if (
            isinstance(parsed, GatheringTurn)
            and parsed.phase == "gathering"
            and parsed.intent == Intent.redirect
        ):
            streak += 1
            continue

        break

    return streak


def should_close_for_redirects(history_including_current: list[dict[str, Any]]) -> bool:
    return consecutive_redirects(history_including_current) >= MAX_CONSECUTIVE_REDIRECTS
