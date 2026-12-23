from __future__ import annotations

from collections.abc import Sequence
from typing import Any

_SUPPORTED_TYPES = {
    "field_equals",
    "field_not_equals",
    "field_in",
    "field_gte",
    "field_lte",
    "field_is_null",
    "field_not_null",
    "list_len_between",
    "keyword_all",
    "keyword_any",
    "keyword_none",
    "phase_sequence",
    "budget_after",
}

_MISSING = object()


def _resolve_path(payload: dict[str, Any], path: str) -> Any:
    current: Any = payload
    for segment in path.split("."):
        if not isinstance(current, dict) or segment not in current:
            return _MISSING
        current = current[segment]
    return current


def _missing_path_result(assertion_type: str, path: str) -> tuple[bool, str]:
    if assertion_type == "field_not_equals":
        return True, f"PASS: missing path {path!r} is treated as not-equals"
    return False, f"FAIL: missing path {path!r}"


def evaluate(
    assertion: dict[str, Any],
    target_turn: dict[str, Any],
    *,
    all_turns: Sequence[dict[str, Any]] | None = None,
    budget_after_values: Sequence[int] | None = None,
) -> tuple[bool, str]:
    assertion_type = assertion.get("type")
    if assertion_type not in _SUPPORTED_TYPES:
        return False, f"FAIL: unsupported assertion type {assertion_type!r}"

    if assertion_type == "phase_sequence":
        if all_turns is None:
            return False, "FAIL: phase_sequence requires all_turns"
        actual = [str(turn.get("phase")) for turn in all_turns]
        expected = assertion["phases"]
        if actual == expected:
            return True, "PASS: phase sequence matches"
        return False, f"FAIL: phase sequence mismatch expected={expected!r} actual={actual!r}"

    if assertion_type == "budget_after":
        if budget_after_values is None:
            return False, "FAIL: budget_after requires budget_after_values"
        turn_index = int(assertion["turn"])
        expected_value = int(assertion["value"])
        if turn_index < 0 or turn_index >= len(budget_after_values):
            return False, f"FAIL: budget_after turn index {turn_index} is out of range"
        actual_value = int(budget_after_values[turn_index])
        if actual_value == expected_value:
            return True, "PASS: budget_after matched"
        return (
            False,
            f"FAIL: budget_after mismatch expected={expected_value} actual={actual_value}",
        )

    path = assertion["path"]
    actual_value = _resolve_path(target_turn, path)
    if actual_value is _MISSING:
        return _missing_path_result(assertion_type, path)

    if assertion_type == "field_equals":
        expected_value = assertion["value"]
        if actual_value == expected_value:
            return True, "PASS: field_equals matched"
        return False, f"FAIL: field_equals expected={expected_value!r} actual={actual_value!r}"

    if assertion_type == "field_not_equals":
        forbidden_value = assertion["value"]
        if actual_value != forbidden_value:
            return True, "PASS: field_not_equals matched"
        return (
            False,
            f"FAIL: field_not_equals expected value to differ from {forbidden_value!r}",
        )

    if assertion_type == "field_in":
        allowed_values = assertion["values"]
        if actual_value in allowed_values:
            return True, "PASS: field_in matched"
        return False, f"FAIL: field_in expected one of {allowed_values!r} actual={actual_value!r}"

    if assertion_type == "field_gte":
        lower_bound = assertion["value"]
        if actual_value >= lower_bound:
            return True, "PASS: field_gte matched"
        return False, f"FAIL: field_gte expected>={lower_bound!r} actual={actual_value!r}"

    if assertion_type == "field_lte":
        upper_bound = assertion["value"]
        if actual_value <= upper_bound:
            return True, "PASS: field_lte matched"
        return False, f"FAIL: field_lte expected<={upper_bound!r} actual={actual_value!r}"

    if assertion_type == "field_is_null":
        if actual_value is None:
            return True, "PASS: field_is_null matched"
        return False, f"FAIL: field_is_null expected=None actual={actual_value!r}"

    if assertion_type == "field_not_null":
        if actual_value is not None:
            return True, "PASS: field_not_null matched"
        return False, "FAIL: field_not_null expected a non-null value"

    if assertion_type == "list_len_between":
        if not isinstance(actual_value, list):
            return False, (
                f"FAIL: list_len_between expected list actual={type(actual_value).__name__}"
            )
        min_len = int(assertion["min"])
        max_len = int(assertion["max"])
        actual_len = len(actual_value)
        if min_len <= actual_len <= max_len:
            return True, "PASS: list_len_between matched"
        return (
            False,
            f"FAIL: list_len_between expected {min_len}<=len<={max_len} actual={actual_len}",
        )

    if assertion_type in {"keyword_all", "keyword_any", "keyword_none"}:
        if not isinstance(actual_value, str):
            return False, f"FAIL: {assertion_type} requires a string target"
        lowered = actual_value.lower()
        keywords = [str(item).lower() for item in assertion["keywords"]]

        if assertion_type == "keyword_all":
            missing = [item for item in keywords if item not in lowered]
            if not missing:
                return True, "PASS: keyword_all matched"
            return False, f"FAIL: keyword_all missing keywords {missing!r}"

        if assertion_type == "keyword_any":
            if any(item in lowered for item in keywords):
                return True, "PASS: keyword_any matched"
            return False, "FAIL: keyword_any found no matching keyword"

        present = [item for item in keywords if item in lowered]
        if not present:
            return True, "PASS: keyword_none matched"
        return False, f"FAIL: keyword_none found forbidden keywords {present!r}"

    return False, f"FAIL: unhandled assertion type {assertion_type!r}"
