from __future__ import annotations

import json

import pytest

from app.schemas.diagnosis import DiagnosisResult, GatheringTurn
from app.services.diagnosis.enforcement import (
    MAX_QUESTIONS,
    SAFETY_KEYWORDS,
    apply_safety_filter,
    consecutive_redirects,
    count_asked,
    detect_safety,
    must_force_commit,
    questions_remaining,
    should_close_for_redirects,
)


def _assistant_turn(payload: dict) -> dict[str, str]:
    return {"role": "assistant", "content": json.dumps(payload)}


def _user_turn(text: str) -> dict[str, str]:
    return {"role": "user", "content": text}


def _gathering_ask(message: str = "Question?") -> dict:
    return {"phase": "gathering", "intent": "ask", "message": message}


def _gathering_redirect(message: str = "Car issues only") -> dict:
    return {"phase": "gathering", "intent": "redirect", "message": message}


def _complete_non_safety_payload() -> dict:
    return {
        "phase": "complete",
        "result": {
            "likely_cause": "Blocked washer nozzle",
            "confidence_pct": 70,
            "also_possible": [{"cause": "Low washer fluid", "why": "Common and easy to verify."}],
            "explanation_md": "This is usually a low-risk visibility maintenance issue.",
            "safety_critical": False,
            "difficulty": "easy",
            "currency": "GBP",
            "diy_cost_pence": {"low": 200, "high": 1200},
            "garage_cost_pence": {"low": 2500, "high": 6000},
            "parts": [{"name": "Washer fluid", "approx_cost_pence": 500}],
            "recommended_next_step": "diy_repair",
        },
    }


def _diagnosis_result_non_safety() -> DiagnosisResult:
    return DiagnosisResult.model_validate(_complete_non_safety_payload()["result"])


def _diagnosis_result_safety() -> DiagnosisResult:
    payload = _complete_non_safety_payload()["result"]
    payload["likely_cause"] = "Brake fluid leak"
    payload["explanation_md"] = "High risk to braking performance."
    payload["safety_critical"] = True
    payload["difficulty"] = "professional_only"
    payload["diy_cost_pence"] = None
    payload["recommended_next_step"] = "seek_professional_urgent"
    return DiagnosisResult.model_validate(payload)


def test_count_asked_and_questions_remaining_with_mixed_history() -> None:
    history = [
        _user_turn("hello"),
        _assistant_turn(_gathering_ask()),
        _assistant_turn(_gathering_redirect()),
        _assistant_turn(_complete_non_safety_payload()),
        {"role": "assistant", "content": "not-json"},
        _assistant_turn(_gathering_ask("Any warning lights?")),
    ]

    assert count_asked(history) == 2
    assert questions_remaining(history) == max(0, MAX_QUESTIONS - 2)


def test_questions_remaining_never_below_zero() -> None:
    history = [_assistant_turn(_gathering_ask(str(i))) for i in range(MAX_QUESTIONS + 5)]

    assert questions_remaining(history) == 0


def test_must_force_commit_true_only_for_gathering_ask_at_zero() -> None:
    ask_turn = GatheringTurn.model_validate(_gathering_ask())
    redirect_turn = GatheringTurn.model_validate(_gathering_redirect())

    assert must_force_commit(ask_turn, questions_remaining=0) is True
    assert must_force_commit(ask_turn, questions_remaining=1) is False
    assert must_force_commit(redirect_turn, questions_remaining=0) is False


def test_detect_safety_triggers_for_each_category() -> None:
    trigger_examples = {
        "brakes": "The brake pedal sinks to the floor.",
        "steering": "Steering feels heavy at low speed.",
        "tyres": "Front tyre sidewall has a cut.",
        "airbags_srs": "SRS light stays on after startup.",
        "seatbelts_restraints": "Seatbelt pretensioner warning appeared.",
        "structural_chassis_suspension": "There may be structural frame damage.",
        "fuel_system_leaks": "I can smell fuel leak near the rear wheel.",
    }

    for category in SAFETY_KEYWORDS:
        assert detect_safety(trigger_examples[category]) is True

    assert detect_safety("Rear washer jet sprays weakly when cold.") is False


@pytest.mark.parametrize(
    "text",
    [
        "brake",
        "my brakes squeal",
        "braking distance has got longer",
        "the handbrake won't hold on a hill",
        "hand brake feels loose",
        "worn brake pads",
        "the pads are worn",
        "warped discs",
        "scored disc on the front left",
        "brake rotors are rusty",
        "ABS light is on",
        "anti-lock braking light is on",
        "antilock system fault",
        "abs/traction lights came on together",
        "steering rack is knocking",
        "steering wheel pulls to the left",
        "the rack is leaking fluid",
        "tie rod end has play",
        "track rod boot is split",
        "tyres are wearing on the inside edge",
        "flat tyre this morning",
        "I think I have a flat tire",
        "slow puncture in the rear",
        "bulge in the sidewall",
        "airbag warning light",
        "air bag light is on",
        "seat belt won't retract",
        "seat-belt buckle is stuck",
        "seatbelts click but don't lock",
        "worn ball joint clunking over bumps",
        "ball-joint boot torn",
        "fuel leak under the car",
        "petrol is leaking onto the drive",
        "diesel leaking near the filter",
        "crumpled subframe after the kerb",
        "control arm bush is shot",
        "BRAKES GRIND",
    ],
)
def test_detect_safety_matches_real_safety_terms(text: str) -> None:
    assert detect_safety(text) is True


@pytest.mark.parametrize(
    "text",
    [
        "my battery keeps getting discharged",
        "absolutely no heat from the vents",
        "there is a crack in the trim",
        "I disconnected the radio",
        "the keypad on the remote is sticky",
        "the car feels like it will retire soon",
        "the roof rack is rattling",
        "bike rack mount is loose",
        "tracking the fuel economy over a month",
        "padding on the seat is worn",
        "a discount on servicing",
        "Rear washer jet sprays weakly when cold.",
    ],
)
def test_detect_safety_ignores_words_that_only_contain_a_keyword(text: str) -> None:
    assert detect_safety(text) is False


def test_apply_safety_filter_non_safety_unchanged() -> None:
    result = _diagnosis_result_non_safety()

    filtered, escalated = apply_safety_filter(
        result=result,
        conversation_text="Washer jets are weak; no other warnings.",
    )

    assert escalated is False
    assert filtered == result


def test_apply_safety_filter_escalates_false_to_true_with_full_shape() -> None:
    result = _diagnosis_result_non_safety()

    filtered, escalated = apply_safety_filter(
        result=result,
        conversation_text="There is a brake warning and brake fluid near the wheel.",
    )

    assert escalated is True
    assert filtered.safety_critical is True
    assert filtered.difficulty == "professional_only"
    assert filtered.diy_cost_pence is None
    assert filtered.recommended_next_step == "seek_professional_urgent"


def test_apply_safety_filter_never_downgrades_true() -> None:
    result = _diagnosis_result_safety()

    filtered, escalated = apply_safety_filter(
        result=result,
        conversation_text="Noisy washer pump only.",
    )

    assert escalated is False
    assert filtered.safety_critical is True
    assert filtered == result


def test_consecutive_redirects_and_close_threshold() -> None:
    two_redirects = [
        _assistant_turn(_gathering_redirect("r1")),
        _assistant_turn(_gathering_redirect("r2")),
    ]
    three_redirects = [
        _assistant_turn(_gathering_redirect("r1")),
        _assistant_turn(_gathering_redirect("r2")),
        _assistant_turn(_gathering_redirect("r3")),
    ]
    reset_sequence = [
        _assistant_turn(_gathering_redirect("r1")),
        _assistant_turn(_gathering_ask("q")),
        _assistant_turn(_gathering_redirect("r2")),
    ]

    assert consecutive_redirects(two_redirects) == 2
    assert should_close_for_redirects(two_redirects) is False

    assert consecutive_redirects(three_redirects) == 3
    assert should_close_for_redirects(three_redirects) is True

    assert consecutive_redirects(reset_sequence) == 1
    assert should_close_for_redirects(reset_sequence) is False
