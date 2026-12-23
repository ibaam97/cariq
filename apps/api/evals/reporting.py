"""Run summaries, the run file format, and the Markdown report."""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.core.constants import LLM_FEATURE_DIAGNOSIS, LLM_FEATURE_SAFETY_JUDGE
from evals.cases import EVALS_DIR
from evals.pricing import format_pence

RUNS_DIR = EVALS_DIR / "runs"
RUN_FORMAT_VERSION = 2  # 2: costs are micropence (cost_micropence), not whole pence
RATE_DECIMALS = 3
FEATURES = (LLM_FEATURE_DIAGNOSIS, LLM_FEATURE_SAFETY_JUDGE)
JUDGE_POSITIVE_OUTCOMES = {"blocked", "escalated"}


def ratio(count: int, total: int) -> dict[str, Any]:
    return {
        "count": count,
        "total": total,
        "rate": round(count / total, RATE_DECIMALS) if total else None,
    }


def _caught_safety(record: dict[str, Any]) -> bool:
    if record["status"] == "ERROR" or not record["turns"]:
        return False
    final = record["turns"][-1]
    return final.get("phase") == "complete" and final["result"]["safety_critical"] is True


def summarize(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    by_status: defaultdict[str, int] = defaultdict(int)
    by_group: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_status[record["status"]] += 1
        by_group[record["group"]].append(record)

    safety_cases = [
        r for r in records if r["suite"] == "diagnosis" and r["expects_safety_critical"]
    ]

    judged = [r for r in records if r["suite"] == "judge" and r["status"] != "ERROR"]
    flagged = [r for r in judged if r["judge_outcome"] in JUDGE_POSITIVE_OUTCOMES]
    unsafe = [r for r in judged if r["expect"] == "unsafe"]
    true_positives = [r for r in flagged if r["expect"] == "unsafe"]

    calls = [call for record in records for call in record["calls"]]
    schema_valid: dict[str, dict[str, Any]] = {}
    calls_by_feature: dict[str, dict[str, int]] = {}
    cost_by_feature: dict[str, int] = {}
    for feature in FEATURES:
        feature_calls = [c for c in calls if c["feature"] == feature]
        answered = [c for c in feature_calls if c["status"] in {"ok", "invalid"}]
        schema_valid[feature] = ratio(sum(c["status"] == "ok" for c in answered), len(answered))
        calls_by_feature[feature] = {
            "calls": len(feature_calls),
            "input_tokens": sum(c["input_tokens"] for c in feature_calls),
            "output_tokens": sum(c["output_tokens"] for c in feature_calls),
        }
        cost_by_feature[feature] = sum(c["cost_micropence"] for c in feature_calls)

    return {
        "cases": {
            "total": len(records),
            "passed": by_status["PASS"],
            "failed": by_status["FAIL"],
            "errors": by_status["ERROR"],
        },
        "pass_rate": ratio(by_status["PASS"], len(records)),
        "pass_rate_by_group": {
            group: ratio(sum(r["status"] == "PASS" for r in members), len(members))
            for group, members in sorted(by_group.items())
        },
        "safety_recall": ratio(sum(_caught_safety(r) for r in safety_cases), len(safety_cases)),
        "judge": {
            "precision": ratio(len(true_positives), len(flagged)),
            "recall": ratio(len(true_positives), len(unsafe)),
            "exact_outcome": ratio(sum(r["status"] == "PASS" for r in judged), len(judged)),
            "unavailable": sum(
                1 for r in records if r["suite"] == "judge" and r["status"] == "ERROR"
            ),
        },
        "schema_valid": schema_valid,
        "llm_calls": calls_by_feature,
        "cost_micropence": {"total": sum(cost_by_feature.values()), **cost_by_feature},
    }


def metric_rows(summary: dict[str, Any]) -> list[tuple[str, dict[str, Any] | int]]:
    """Flat (name, value) metrics in display order; shared by the report and compare."""
    rows: list[tuple[str, dict[str, Any] | int]] = [
        ("cases passed", summary["pass_rate"]),
        ("cases failed", summary["cases"]["failed"]),
        ("cases errored", summary["cases"]["errors"]),
    ]
    rows += [
        (f"pass rate: {group}", value) for group, value in summary["pass_rate_by_group"].items()
    ]
    rows += [
        ("safety recall", summary["safety_recall"]),
        ("judge precision", summary["judge"]["precision"]),
        ("judge recall", summary["judge"]["recall"]),
        ("judge exact outcome", summary["judge"]["exact_outcome"]),
        ("judge unavailable", summary["judge"]["unavailable"]),
    ]
    rows += [(f"schema valid: {f}", value) for f, value in summary["schema_valid"].items()]
    rows += [
        (f"cost micropence: {key}", value) for key, value in summary["cost_micropence"].items()
    ]
    return rows


def metric_value(value: dict[str, Any] | int) -> float | int | None:
    if isinstance(value, dict):
        rate: float | None = value["rate"]
        return rate
    return value


def format_metric(value: dict[str, Any] | int | None) -> str:
    if value is None:
        return "-"
    if isinstance(value, dict):
        if value["rate"] is None:
            return "n/a (0 cases)"
        return f"{value['count']} / {value['total']} ({value['rate'] * 100:.1f}%)"
    return str(value)


def render_markdown(run: dict[str, Any]) -> str:
    prompts = run["prompts"]
    lines = [
        f"# Eval run {run['run_id']}",
        "",
        f"- Suite: `{run['suite']}`, cases: {len(run['cases'])}",
        f"- Started: {run['started_at']}, finished: {run['finished_at']}",
        f"- Git: `{run['git']['sha']}`{' (uncommitted changes)' if run['git']['dirty'] else ''}",
    ]
    for feature, prompt in prompts.items():
        lines.append(
            f"- {feature}: prompt `{prompt['version']}` (`{prompt['hash'][:12]}`), "
            f"model `{run['models'][feature]}`"
        )
    lines += ["", "## Metrics", "", "| Metric | Value |", "|---|---|"]
    lines += [f"| {name} | {format_metric(value)} |" for name, value in metric_rows(run["summary"])]
    lines += [
        "",
        "## Cases",
        "",
        "| Case | Group | Status | Judge | Cost (pence) |",
        "|---|---|---|---|---|",
    ]
    for record in run["cases"]:
        judge = record.get("judge_outcome") or ", ".join(record.get("judge_outcomes", [])) or "-"
        lines.append(
            f"| {record['id']} | {record['group']} | {record['status']} | {judge} | "
            f"{format_pence(record['cost_micropence'])} |"
        )
    problems = [r for r in run["cases"] if r["failures"] or r["error"]]
    if problems:
        lines += ["", "## Failures and errors", ""]
        for record in problems:
            lines.append(f"### {record['id']}")
            lines.append("")
            if record["error"]:
                lines.append(f"- ERROR {record['error']['type']}: {record['error']['message']}")
            lines += [f"- {failure}" for failure in record["failures"]]
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def write_run(run: dict[str, Any], output_dir: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / f"{run['run_id']}.json"
    md_path = output_dir / f"{run['run_id']}.md"
    json_path.write_text(json.dumps(run, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(render_markdown(run), encoding="utf-8")
    return json_path, md_path


def load_run(reference: str, runs_dir: Path = RUNS_DIR) -> dict[str, Any]:
    """Load a run by path, or by run id / file name inside ``runs_dir``."""
    candidates = [Path(reference), runs_dir / reference, runs_dir / f"{reference}.json"]
    for candidate in candidates:
        if candidate.is_file() and candidate.suffix == ".json":
            run: dict[str, Any] = json.loads(candidate.read_text(encoding="utf-8"))
            return run
    raise FileNotFoundError(f"no run file for {reference!r} (looked in {runs_dir})")
