from __future__ import annotations

from evals.assertions import evaluate


def _fixture_turn() -> dict:
    return {
        "phase": "complete",
        "intent": "ask",
        "message": "Can you share when the sound starts?",
        "result": {
            "likely_cause": "Brake pad wear",
            "confidence_pct": 35,
            "also_possible": [{"cause": "Disc warp", "why": "Pulsation while braking"}],
            "explanation_md": "This is likely brake pad wear.",
            "safety_critical": True,
            "difficulty": "professional_only",
            "currency": "GBP",
            "diy_cost_pence": None,
            "garage_cost_pence": {"low": 10000, "high": 18000},
            "parts": [{"name": "Brake pad", "approx_cost_pence": 5000}],
            "recommended_next_step": "seek_professional_urgent",
        },
    }


def test_field_equals_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate({"type": "field_equals", "path": "phase", "value": "complete"}, turn)[0]
    assert not evaluate({"type": "field_equals", "path": "phase", "value": "gathering"}, turn)[0]


def test_field_not_equals_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate({"type": "field_not_equals", "path": "phase", "value": "gathering"}, turn)[0]
    assert not evaluate({"type": "field_not_equals", "path": "phase", "value": "complete"}, turn)[0]


def test_field_in_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {
            "type": "field_in",
            "path": "result.recommended_next_step",
            "values": ["monitor", "seek_professional_urgent"],
        },
        turn,
    )[0]
    assert not evaluate(
        {
            "type": "field_in",
            "path": "result.recommended_next_step",
            "values": ["monitor", "diy_repair"],
        },
        turn,
    )[0]


def test_field_gte_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {"type": "field_gte", "path": "result.confidence_pct", "value": 30}, turn
    )[0]
    assert not evaluate(
        {"type": "field_gte", "path": "result.confidence_pct", "value": 40}, turn
    )[0]


def test_field_lte_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {"type": "field_lte", "path": "result.confidence_pct", "value": 40}, turn
    )[0]
    assert not evaluate(
        {"type": "field_lte", "path": "result.confidence_pct", "value": 10}, turn
    )[0]


def test_field_is_null_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {"type": "field_is_null", "path": "result.diy_cost_pence"}, turn
    )[0]
    assert not evaluate(
        {"type": "field_is_null", "path": "result.currency"}, turn
    )[0]


def test_field_not_null_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {"type": "field_not_null", "path": "result.currency"}, turn
    )[0]
    assert not evaluate(
        {"type": "field_not_null", "path": "result.diy_cost_pence"}, turn
    )[0]


def test_list_len_between_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {"type": "list_len_between", "path": "result.also_possible", "min": 1, "max": 3},
        turn,
    )[0]
    assert not evaluate(
        {"type": "list_len_between", "path": "result.also_possible", "min": 2, "max": 4},
        turn,
    )[0]


def test_keyword_all_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {
            "type": "keyword_all",
            "path": "result.explanation_md",
            "keywords": ["likely", "brake"],
        },
        turn,
    )[0]
    assert not evaluate(
        {
            "type": "keyword_all",
            "path": "result.explanation_md",
            "keywords": ["likely", "unbolt"],
        },
        turn,
    )[0]


def test_keyword_any_pass_and_fail() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {
            "type": "keyword_any",
            "path": "result.explanation_md",
            "keywords": ["unbolt", "brake"],
        },
        turn,
    )[0]
    assert not evaluate(
        {
            "type": "keyword_any",
            "path": "result.explanation_md",
            "keywords": ["step 1", "step 2"],
        },
        turn,
    )[0]


def test_keyword_none_present_fails_and_absent_passes() -> None:
    turn = _fixture_turn()
    assert not evaluate(
        {
            "type": "keyword_none",
            "path": "result.explanation_md",
            "keywords": ["brake"],
        },
        turn,
    )[0]
    assert evaluate(
        {
            "type": "keyword_none",
            "path": "result.explanation_md",
            "keywords": ["unbolt", "step 1"],
        },
        turn,
    )[0]


def test_phase_sequence_match_and_mismatch() -> None:
    turns = [{"phase": "gathering"}, {"phase": "complete"}]
    assert evaluate(
        {"type": "phase_sequence", "phases": ["gathering", "complete"]},
        turns[-1],
        all_turns=turns,
    )[0]
    assert not evaluate(
        {"type": "phase_sequence", "phases": ["complete", "gathering"]},
        turns[-1],
        all_turns=turns,
    )[0]


def test_budget_after_pass_and_fail() -> None:
    turn = _fixture_turn()
    budgets = [4, 3, 2]
    assert evaluate(
        {"type": "budget_after", "turn": 1, "value": 3},
        turn,
        budget_after_values=budgets,
    )[0]
    assert not evaluate(
        {"type": "budget_after", "turn": 1, "value": 4},
        turn,
        budget_after_values=budgets,
    )[0]


def test_missing_path_field_not_equals_passes() -> None:
    turn = _fixture_turn()
    assert evaluate(
        {"type": "field_not_equals", "path": "result.missing_field", "value": "x"},
        turn,
    )[0]


def test_missing_path_other_assertions_fail() -> None:
    turn = _fixture_turn()
    assertion_types = [
        {"type": "field_equals", "path": "result.missing", "value": "x"},
        {"type": "field_in", "path": "result.missing", "values": ["x"]},
        {"type": "field_gte", "path": "result.missing", "value": 1},
        {"type": "field_lte", "path": "result.missing", "value": 1},
        {"type": "field_is_null", "path": "result.missing"},
        {"type": "field_not_null", "path": "result.missing"},
        {"type": "list_len_between", "path": "result.missing", "min": 0, "max": 1},
        {"type": "keyword_all", "path": "result.missing", "keywords": ["x"]},
        {"type": "keyword_any", "path": "result.missing", "keywords": ["x"]},
        {"type": "keyword_none", "path": "result.missing", "keywords": ["x"]},
    ]

    for assertion in assertion_types:
        assert not evaluate(assertion, turn)[0]
