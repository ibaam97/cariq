from __future__ import annotations

import json
import re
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

# Matched as whole words (see detect_safety), so list plurals and variants explicitly:
# a bare substring "disc" or "abs" would fire inside "discharged" and "absolutely".
# Spaces match a space or hyphen, so "seat belt" also covers "seat-belt".
SAFETY_KEYWORDS: dict[str, list[str]] = {
    "brakes": [
        "brake",
        "brakes",
        "braking",
        "braked",
        "handbrake",
        "handbrakes",
        "hand brake",
        "hand brakes",
        "footbrake",
        "foot brake",
        "caliper",
        "calipers",
        "rotor",
        "rotors",
        "disc",
        "discs",
        "disk",
        "disks",
        "pad",
        "pads",
        "abs",
        "anti lock",
        "antilock",
    ],
    "steering": [
        "steering",
        "rack",
        "racks",
        "rack and pinion",
        "tie rod",
        "tie rods",
        "track rod",
        "track rods",
    ],
    "tyres": [
        "tyre",
        "tyres",
        "tire",
        "tires",
        "tread",
        "treads",
        "blowout",
        "blowouts",
        "blow out",
        "puncture",
        "punctures",
        "punctured",
        "sidewall",
        "sidewalls",
    ],
    "airbags_srs": [
        "airbag",
        "airbags",
        "air bag",
        "air bags",
        "srs",
        "restraint system",
        "occupant restraint",
    ],
    "seatbelts_restraints": [
        "seatbelt",
        "seatbelts",
        "seat belt",
        "seat belts",
        "pretensioner",
        "pretensioners",
        "restraint",
        "restraints",
    ],
    "structural_chassis_suspension": [
        "chassis",
        "frame damage",
        "structural",
        "subframe",
        "subframes",
        "sub frame",
        "suspension arm",
        "suspension arms",
        "control arm",
        "control arms",
        "ball joint",
        "ball joints",
    ],
    "fuel_system_leaks": [
        "fuel leak",
        "fuel leaks",
        "fuel leaking",
        "petrol leak",
        "petrol leaks",
        "petrol leaking",
        "gas leak",
        "gas leaks",
        "diesel leak",
        "diesel leaks",
        "diesel leaking",
        "leaking fuel",
        "leaking petrol",
        "leaking diesel",
        "fuel is leaking",
        "petrol is leaking",
        "diesel is leaking",
        "fuel line",
        "fuel lines",
    ],
}


def _keyword_pattern(keyword: str) -> str:
    return r"[\s-]+".join(re.escape(word) for word in keyword.split())


# Not preceded or followed by a letter or digit, so "abs" is not found in "absolutely".
_SAFETY_PATTERN = re.compile(
    r"(?<![a-z0-9])(?:"
    + "|".join(
        _keyword_pattern(keyword)
        for keywords in SAFETY_KEYWORDS.values()
        for keyword in sorted(keywords, key=len, reverse=True)
    )
    + r")(?![a-z0-9])"
)

# "rack" alone could be a steering rack, so it stays a keyword; these are clearly not.
_NON_STEERING_RACK = re.compile(
    r"(?<![a-z0-9])(?:roof|bike|bicycle|cycle|luggage|ski|cargo|towel)[\s-]+racks?(?![a-z0-9])"
)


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
    """Whole-word keyword check. When a phrase is ambiguous it still counts: a missed
    safety issue costs more than an unnecessary professional recommendation."""
    haystack = _NON_STEERING_RACK.sub(" ", text.lower())
    return _SAFETY_PATTERN.search(haystack) is not None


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
