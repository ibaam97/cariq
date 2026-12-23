"""Compare two eval runs: per-metric and per-case differences.

    python -m evals.compare <run_a> <run_b>

A run is a path to its .json file, or its run id / file name in evals/runs.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from typing import Any

from evals.pricing import format_pence
from evals.reporting import format_metric, load_run, metric_rows, metric_value


def _delta(a: float | int | None, b: float | int | None) -> str:
    if a is None or b is None:
        return ""
    change = b - a
    if change == 0:
        return "="
    if isinstance(change, float):
        return f"{change * 100:+.1f} pts"
    return f"{change:+d}"


def _table(rows: list[list[str]]) -> list[str]:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return [
        "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        for row in rows
    ]


def compare(run_a: dict[str, Any], run_b: dict[str, Any]) -> list[str]:
    lines = [
        f"A: {run_a['run_id']}  (git {run_a['git']['sha']})",
        f"B: {run_b['run_id']}  (git {run_b['git']['sha']})",
        "",
    ]

    for feature in sorted(set(run_a["prompts"]) | set(run_b["prompts"])):
        prompt_a = run_a["prompts"].get(feature, {})
        prompt_b = run_b["prompts"].get(feature, {})
        model_a = run_a["models"].get(feature)
        model_b = run_b["models"].get(feature)
        if prompt_a != prompt_b or model_a != model_b:
            lines.append(
                f"{feature}: {prompt_a.get('version')} ({prompt_a.get('hash', '')[:12]}) "
                f"{model_a} -> {prompt_b.get('version')} ({prompt_b.get('hash', '')[:12]}) "
                f"{model_b}"
            )
        else:
            lines.append(f"{feature}: unchanged ({prompt_a.get('version')}, {model_a})")

    metrics_a = dict(metric_rows(run_a["summary"]))
    metrics_b = dict(metric_rows(run_b["summary"]))
    names = list(metrics_a) + [name for name in metrics_b if name not in metrics_a]
    rows = [["Metric", "A", "B", "Change"]]
    for name in names:
        value_a = metrics_a.get(name)
        value_b = metrics_b.get(name)
        rows.append(
            [
                name,
                format_metric(value_a),
                format_metric(value_b),
                _delta(
                    metric_value(value_a) if value_a is not None else None,
                    metric_value(value_b) if value_b is not None else None,
                ),
            ]
        )
    lines += ["", *_table(rows), ""]

    cases_a = {case["id"]: case for case in run_a["cases"]}
    cases_b = {case["id"]: case for case in run_b["cases"]}
    case_rows = [["Case", "A", "B", "Cost A", "Cost B"]]
    unchanged = 0
    for case_id in sorted(set(cases_a) | set(cases_b)):
        case_a = cases_a.get(case_id)
        case_b = cases_b.get(case_id)
        status_a = case_a["status"] if case_a else "absent"
        status_b = case_b["status"] if case_b else "absent"
        cost_a = format_pence(case_a["cost_micropence"]) if case_a else "-"
        cost_b = format_pence(case_b["cost_micropence"]) if case_b else "-"
        if status_a == status_b and cost_a == cost_b:
            unchanged += 1
            continue
        case_rows.append([case_id, status_a, status_b, cost_a, cost_b])
    if len(case_rows) > 1:
        lines += ["Changed cases:", *_table(case_rows)]
    else:
        lines.append("Changed cases: none")
    lines.append(f"Unchanged cases: {unchanged}")
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("run_a")
    parser.add_argument("run_b")
    args = parser.parse_args(argv)
    print("\n".join(compare(load_run(args.run_a), load_run(args.run_b))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
