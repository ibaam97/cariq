from __future__ import annotations

import pytest
from pydantic import TypeAdapter, ValidationError

from app.schemas.diagnosis import (
    CompleteTurn,
    DiagnosisResult,
    DiagnosisTurn,
    GatheringTurn,
)


def _valid_non_safety_diy_result_payload() -> dict:
    return {
        "likely_cause": "Worn spark plugs",
        "confidence_pct": 68,
        "also_possible": [
            {
                "cause": "Dirty fuel injector",
                "why": (
                    "Injector issues often cause rough idle under load rather than only at startup."
                ),
            }
        ],
        "explanation_md": "This points most strongly to worn spark plugs. Costs are estimates.",
        "safety_critical": False,
        "difficulty": "moderate",
        "currency": "GBP",
        "diy_cost_pence": {"low": 2500, "high": 6000},
        "garage_cost_pence": {"low": 9000, "high": 18000},
        "parts": [
            {"name": "Spark plugs", "approx_cost_pence": 3500},
            {"name": "Ignition coil", "approx_cost_pence": None},
        ],
        "recommended_next_step": "diy_repair",
    }


def _valid_safety_result_payload() -> dict:
    return {
        "likely_cause": "Brake fluid leak",
        "confidence_pct": 72,
        "also_possible": [
            {
                "cause": "Master cylinder failure",
                "why": (
                    "A failing master cylinder can cause a sinking pedal "
                    "even without visible leaks."
                ),
            }
        ],
        "explanation_md": (
            "This is safety-critical and should be checked by a professional promptly."
        ),
        "safety_critical": True,
        "difficulty": "professional_only",
        "currency": "GBP",
        "diy_cost_pence": None,
        "garage_cost_pence": {"low": 15000, "high": 45000},
        "parts": [{"name": "Brake line", "approx_cost_pence": None}],
        "recommended_next_step": "seek_professional_urgent",
    }


def test_safety_critical_with_easy_difficulty_fails() -> None:
    payload = _valid_safety_result_payload()
    payload["difficulty"] = "easy"

    with pytest.raises(ValidationError):
        DiagnosisResult.model_validate(payload)


def test_safety_critical_with_diy_cost_set_fails() -> None:
    payload = _valid_safety_result_payload()
    payload["diy_cost_pence"] = {"low": 1000, "high": 2000}

    with pytest.raises(ValidationError):
        DiagnosisResult.model_validate(payload)


def test_next_step_diy_repair_with_advanced_difficulty_fails() -> None:
    payload = _valid_non_safety_diy_result_payload()
    payload["difficulty"] = "advanced"

    with pytest.raises(ValidationError):
        DiagnosisResult.model_validate(payload)


def test_also_possible_repeating_likely_cause_fails() -> None:
    payload = _valid_non_safety_diy_result_payload()
    payload["also_possible"] = [
        {
            "cause": payload["likely_cause"],
            "why": "Repeating the likely cause is not allowed.",
        }
    ]

    with pytest.raises(ValidationError):
        DiagnosisResult.model_validate(payload)


def test_fully_valid_safety_critical_result_passes() -> None:
    result = DiagnosisResult.model_validate(_valid_safety_result_payload())

    assert result.safety_critical is True
    assert result.diy_cost_pence is None
    assert result.difficulty == "professional_only"
    assert result.recommended_next_step == "seek_professional_urgent"


def test_fully_valid_non_safety_diy_result_passes() -> None:
    result = DiagnosisResult.model_validate(_valid_non_safety_diy_result_payload())

    assert result.safety_critical is False
    assert result.diy_cost_pence is not None
    assert result.recommended_next_step == "diy_repair"


def test_gathering_turn_with_intent_ask_and_non_empty_message_passes() -> None:
    turn = GatheringTurn.model_validate(
        {"phase": "gathering", "intent": "ask", "message": "Can you describe when this happens?"}
    )

    assert turn.phase == "gathering"
    assert turn.intent == "ask"


def test_discriminated_union_parses_both_shapes_from_raw_dict() -> None:
    adapter = TypeAdapter(DiagnosisTurn)

    gathering = adapter.validate_python(
        {
            "phase": "gathering",
            "intent": "redirect",
            "message": "I can help with car fault symptoms. What is the symptom?",
        }
    )
    complete = adapter.validate_python(
        {
            "phase": "complete",
            "result": _valid_non_safety_diy_result_payload(),
        }
    )

    assert isinstance(gathering, GatheringTurn)
    assert isinstance(complete, CompleteTurn)
