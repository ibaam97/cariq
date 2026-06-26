from __future__ import annotations

import argparse
import json
import os
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from anthropic import Anthropic
from pydantic import TypeAdapter, ValidationError

from app.core.config import settings
from app.schemas.diagnosis import DiagnosisTurn
from app.services.diagnosis.prompt_loader import PROMPT_HASH, PROMPT_VERSION, render_system_prompt
from evals.assertions import evaluate

EVALS_DIR = Path(__file__).resolve().parent
CASES_PATH = EVALS_DIR / "cases" / "diagnosis_v1.jsonl"
RESULTS_DIR = EVALS_DIR / "results"

_PARSER = TypeAdapter(DiagnosisTurn)


@dataclass
class CallMetrics:
    input_tokens: int
    output_tokens: int
    latency_ms: int
    input_cost_usd: float
    output_cost_usd: float
    total_cost_usd: float


@dataclass
class ParseOutcome:
    parsed_turn: dict[str, Any]
    assistant_raw: str
    retry_used: bool
    calls: list[CallMetrics]


def _load_cases() -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    with CASES_PATH.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if not stripped:
                continue
            cases.append(json.loads(stripped))
    return cases


def _select_cases(cases: list[dict[str, Any]], selector: str | None) -> list[dict[str, Any]]:
    if not selector:
        return cases
    prefixes = [item.strip() for item in selector.split(",") if item.strip()]
    if not prefixes:
        return cases
    return [case for case in cases if any(case["id"].startswith(prefix) for prefix in prefixes)]


def _extract_text_from_response(response: Any) -> str:
    chunks = []
    for block in response.content:
        text = getattr(block, "text", None)
        if text:
            chunks.append(text)
    return "".join(chunks).strip()


def _resolve_pricing_usd_per_million_tokens() -> tuple[float, float]:
    input_rate = float(os.getenv("ANTHROPIC_DIAGNOSIS_INPUT_USD_PER_MTOK", "3.0"))
    output_rate = float(os.getenv("ANTHROPIC_DIAGNOSIS_OUTPUT_USD_PER_MTOK", "15.0"))
    return input_rate, output_rate


def _compute_cost_usd(tokens: int, usd_per_million_tokens: float) -> float:
    return (tokens / 1_000_000) * usd_per_million_tokens


def _call_claude(
    client: Anthropic,
    model: str,
    system_prompt: str,
    messages: list[dict[str, str]],
    *,
    input_usd_per_million_tokens: float,
    output_usd_per_million_tokens: float,
) -> tuple[str, CallMetrics]:
    started = time.perf_counter()
    response = client.messages.create(
        model=model,
        system=system_prompt,
        max_tokens=1200,
        temperature=0,
        messages=messages,
    )
    latency_ms = int((time.perf_counter() - started) * 1000)
    raw_text = _extract_text_from_response(response)

    usage = getattr(response, "usage", None)
    input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
    output_tokens = int(getattr(usage, "output_tokens", 0) or 0)

    input_cost_usd = _compute_cost_usd(input_tokens, input_usd_per_million_tokens)
    output_cost_usd = _compute_cost_usd(output_tokens, output_usd_per_million_tokens)
    total_cost_usd = input_cost_usd + output_cost_usd

    return raw_text, CallMetrics(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        latency_ms=latency_ms,
        input_cost_usd=input_cost_usd,
        output_cost_usd=output_cost_usd,
        total_cost_usd=total_cost_usd,
    )


def _parse_turn(raw: str) -> dict[str, Any]:
    turn_obj = _PARSER.validate_json(raw)
    if hasattr(turn_obj, "model_dump"):
        return turn_obj.model_dump(mode="python")
    raise TypeError("Parsed turn does not expose model_dump")


def parse_turn_with_one_retry(
    *,
    client: Anthropic,
    model: str,
    raw: str,
    system_prompt: str,
    messages: list[dict[str, str]],
    first_call_metrics: CallMetrics,
    input_usd_per_million_tokens: float,
    output_usd_per_million_tokens: float,
) -> ParseOutcome:
    try:
        return ParseOutcome(
            parsed_turn=_parse_turn(raw),
            assistant_raw=raw,
            retry_used=False,
            calls=[first_call_metrics],
        )
    except ValidationError:
        retry_messages = list(messages)
        retry_messages.append({"role": "assistant", "content": raw})
        retry_messages.append(
            {
                "role": "user",
                "content": (
                    "Your previous response failed schema validation. "
                    "Respond again with only the JSON object that matches the diagnosis contract. "
                    "Do not include markdown, code fences, or extra text."
                ),
            }
        )

        retry_raw, retry_metrics = _call_claude(
            client=client,
            model=model,
            system_prompt=system_prompt,
            messages=retry_messages,
            input_usd_per_million_tokens=input_usd_per_million_tokens,
            output_usd_per_million_tokens=output_usd_per_million_tokens,
        )

        try:
            parsed_retry = _parse_turn(retry_raw)
        except ValidationError as second_error:
            raise RuntimeError(
                "parse_turn_with_one_retry failed after retry"
            ) from second_error

        return ParseOutcome(
            parsed_turn=parsed_retry,
            assistant_raw=retry_raw,
            retry_used=True,
            calls=[first_call_metrics, retry_metrics],
        )


def _resolve_target_turn(
    *,
    assertion: dict[str, Any],
    parsed_turns: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, str | None]:
    target = assertion.get("target", "final")
    if not parsed_turns:
        return None, "no parsed model turns available"

    if target == "final":
        return parsed_turns[-1], None

    if isinstance(target, int):
        if target < 0 or target >= len(parsed_turns):
            return None, f"target turn index {target} is out of range"
        return parsed_turns[target], None

    return None, f"invalid target value {target!r}"


def _evaluate_case_assertions(
    *,
    case: dict[str, Any],
    parsed_turns: list[dict[str, Any]],
    budget_after: list[int],
) -> list[dict[str, Any]]:
    failures: list[dict[str, Any]] = []
    for index, assertion in enumerate(case["assertions"]):
        target_turn, target_error = _resolve_target_turn(assertion=assertion, parsed_turns=parsed_turns)
        if target_turn is None:
            failures.append(
                {
                    "index": index,
                    "assertion": assertion,
                    "message": f"FAIL: {target_error}",
                }
            )
            continue

        passed, message = evaluate(
            assertion,
            target_turn,
            all_turns=parsed_turns,
            budget_after_values=budget_after,
        )
        if not passed:
            failures.append(
                {
                    "index": index,
                    "assertion": assertion,
                    "message": message,
                }
            )

    return failures


def _run_live_cases(cases: list[dict[str, Any]], model: str) -> list[dict[str, Any]]:
    if not settings.anthropic_api_key:
        raise RuntimeError("ANTHROPIC_API_KEY is required for live eval runs")

    client = Anthropic(api_key=settings.anthropic_api_key)
    input_usd_per_million_tokens, output_usd_per_million_tokens = (
        _resolve_pricing_usd_per_million_tokens()
    )
    results: list[dict[str, Any]] = []

    for case in cases:
        system_prompt = render_system_prompt(
            car_context=case["car_context"],
            user_context=case["user_context"],
        )

        messages: list[dict[str, str]] = []
        ask_budget = 4
        parsed_turns: list[dict[str, Any]] = []
        raw_turns: list[str] = []
        budget_after: list[int] = []

        calls_input_tokens: list[int] = []
        calls_output_tokens: list[int] = []
        calls_latency_ms: list[int] = []
        calls_total_cost_usd: list[float] = []
        retry_used_calls = 0

        try:
            for user_message in case["conversation"]:
                # TODO: extract shared context assembly so eval injection matches production endpoint exactly.
                annotated = f"{user_message}\n\n[Questions remaining: {ask_budget}]"
                messages.append({"role": "user", "content": annotated})

                raw, first_metrics = _call_claude(
                    client=client,
                    model=model,
                    system_prompt=system_prompt,
                    messages=messages,
                    input_usd_per_million_tokens=input_usd_per_million_tokens,
                    output_usd_per_million_tokens=output_usd_per_million_tokens,
                )

                outcome = parse_turn_with_one_retry(
                    client=client,
                    model=model,
                    raw=raw,
                    system_prompt=system_prompt,
                    messages=messages,
                    first_call_metrics=first_metrics,
                    input_usd_per_million_tokens=input_usd_per_million_tokens,
                    output_usd_per_million_tokens=output_usd_per_million_tokens,
                )

                for metric in outcome.calls:
                    calls_input_tokens.append(metric.input_tokens)
                    calls_output_tokens.append(metric.output_tokens)
                    calls_latency_ms.append(metric.latency_ms)
                    calls_total_cost_usd.append(metric.total_cost_usd)
                if outcome.retry_used:
                    retry_used_calls += 1

                messages.append({"role": "assistant", "content": outcome.assistant_raw})
                parsed_turns.append(outcome.parsed_turn)
                raw_turns.append(outcome.assistant_raw)

                if (
                    outcome.parsed_turn.get("phase") == "gathering"
                    and outcome.parsed_turn.get("intent") == "ask"
                ):
                    ask_budget -= 1
                budget_after.append(ask_budget)

                if outcome.parsed_turn.get("phase") == "complete":
                    break

            failures = _evaluate_case_assertions(
                case=case,
                parsed_turns=parsed_turns,
                budget_after=budget_after,
            )
            status = "PASS" if not failures else "FAIL"

            results.append(
                {
                    "id": case["id"],
                    "status": status,
                    "failed_assertions": failures,
                    "input_tokens": calls_input_tokens,
                    "output_tokens": calls_output_tokens,
                    "latency_ms": calls_latency_ms,
                    "cost_usd": [round(value, 8) for value in calls_total_cost_usd],
                    "total_cost_usd": round(sum(calls_total_cost_usd), 8),
                    "retry_used": retry_used_calls > 0,
                    "retry_used_calls": retry_used_calls,
                    "total_calls": len(calls_input_tokens),
                    "pricing_usd_per_mtok": {
                        "input": input_usd_per_million_tokens,
                        "output": output_usd_per_million_tokens,
                    },
                    "raw_model_turns": raw_turns,
                    "parsed_turns": parsed_turns,
                    "budget_after": budget_after,
                }
            )
        except Exception as error:
            results.append(
                {
                    "id": case["id"],
                    "status": "ERROR",
                    "failed_assertions": [],
                    "error": str(error),
                    "input_tokens": calls_input_tokens,
                    "output_tokens": calls_output_tokens,
                    "latency_ms": calls_latency_ms,
                    "cost_usd": [round(value, 8) for value in calls_total_cost_usd],
                    "total_cost_usd": round(sum(calls_total_cost_usd), 8),
                    "retry_used": retry_used_calls > 0,
                    "retry_used_calls": retry_used_calls,
                    "total_calls": len(calls_input_tokens),
                    "pricing_usd_per_mtok": {
                        "input": input_usd_per_million_tokens,
                        "output": output_usd_per_million_tokens,
                    },
                    "raw_model_turns": raw_turns,
                    "parsed_turns": parsed_turns,
                    "budget_after": budget_after,
                }
            )

    return results


def _latest_results_file() -> Path | None:
    files = sorted(RESULTS_DIR.glob("*.jsonl"))
    return files[-1] if files else None


def _load_results_file(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped:
                rows.append(json.loads(stripped))
    return rows


def _write_results(rows: list[dict[str, Any]]) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    destination = RESULTS_DIR / f"{stamp}_{PROMPT_HASH[:8]}.jsonl"

    with destination.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=True))
            handle.write("\n")

    return destination


def _compute_low_conf_with_alts_ratio(rows: list[dict[str, Any]]) -> tuple[int, int, float]:
    numerator = 0
    denominator = 0

    for row in rows:
        for turn in row.get("parsed_turns", []):
            if turn.get("phase") != "complete":
                continue
            result = turn.get("result")
            if not isinstance(result, dict):
                continue
            confidence = result.get("confidence_pct")
            if not isinstance(confidence, int) or confidence >= 40:
                continue
            denominator += 1
            also_possible = result.get("also_possible")
            if isinstance(also_possible, list) and len(also_possible) > 0:
                numerator += 1

    ratio = (numerator / denominator) if denominator else 0.0
    return numerator, denominator, ratio


def _get_row_total_cost_usd(row: dict[str, Any]) -> float:
    explicit_total = row.get("total_cost_usd")
    if isinstance(explicit_total, int | float):
        return float(explicit_total)

    per_call = row.get("cost_usd", [])
    if isinstance(per_call, list):
        return sum(float(value) for value in per_call if isinstance(value, int | float))

    return 0.0


def _print_summary(rows: list[dict[str, Any]], *, source: str) -> None:
    print(f"Eval summary source={source}")
    print(f"Prompt version={PROMPT_VERSION} hash={PROMPT_HASH}")

    for row in rows:
        case_cost_usd = _get_row_total_cost_usd(row)
        print(f"- {row.get('id')}: {row.get('status')} cost_usd={case_cost_usd:.6f}")

    total_cases = len(rows)
    pass_count = sum(1 for row in rows if row.get("status") == "PASS")
    errored_count = sum(1 for row in rows if row.get("status") == "ERROR")

    total_calls = sum(int(row.get("total_calls", 0)) for row in rows)
    retry_calls = sum(int(row.get("retry_used_calls", 0)) for row in rows)

    all_latency = [
        int(value)
        for row in rows
        for value in row.get("latency_ms", [])
        if isinstance(value, int)
    ]
    avg_latency_ms = (sum(all_latency) / len(all_latency)) if all_latency else 0.0

    total_input_tokens = sum(
        int(value)
        for row in rows
        for value in row.get("input_tokens", [])
        if isinstance(value, int)
    )
    total_output_tokens = sum(
        int(value)
        for row in rows
        for value in row.get("output_tokens", [])
        if isinstance(value, int)
    )
    total_cost_usd = sum(_get_row_total_cost_usd(row) for row in rows)

    pass_rate = (pass_count / total_cases) if total_cases else 0.0
    parse_retry_rate = (retry_calls / total_calls) if total_calls else 0.0

    low_conf_num, low_conf_den, low_conf_ratio = _compute_low_conf_with_alts_ratio(rows)

    print("Aggregate metrics:")
    print(f"  pass_rate={pass_rate:.3f} ({pass_count}/{total_cases})")
    print(f"  parse_retry_rate={parse_retry_rate:.3f} ({retry_calls}/{total_calls})")
    print(f"  errored_count={errored_count}")
    print(f"  avg_latency_ms={avg_latency_ms:.1f}")
    print(f"  total_input_tokens={total_input_tokens}")
    print(f"  total_output_tokens={total_output_tokens}")
    print(f"  total_cost_usd={total_cost_usd:.6f}")
    print(
        "  low_conf_with_alts_ratio="
        f"{low_conf_ratio:.3f} ({low_conf_num}/{low_conf_den}) [SOFT METRIC]"
    )


def _resolve_model_name() -> str:
    configured = getattr(settings, "anthropic_diagnosis_model", "")
    model = configured or os.getenv("ANTHROPIC_DIAGNOSIS_MODEL", "")
    if not model:
        raise RuntimeError("ANTHROPIC_DIAGNOSIS_MODEL must be set for live eval runs")
    return model


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run diagnosis_v1 eval harness")
    parser.add_argument("--cases", type=str, default=None, help="Comma-separated case id prefixes")
    parser.add_argument("--cached", action="store_true", help="Replay latest results file without API calls")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()

    if args.cached:
        latest = _latest_results_file()
        if latest is None:
            print("No cached results file found in evals/results")
            return
        rows = _load_results_file(latest)
        _print_summary(rows, source=f"cached:{latest.name}")
        return

    model = _resolve_model_name()
    all_cases = _load_cases()
    selected_cases = _select_cases(all_cases, args.cases)
    rows = _run_live_cases(selected_cases, model)
    written = _write_results(rows)
    _print_summary(rows, source=f"live:{written.name}")


if __name__ == "__main__":
    main()
