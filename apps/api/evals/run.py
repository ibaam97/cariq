"""Run eval cases through the production diagnosis and safety-judge paths.

Live runs call the Anthropic API and cost money, so they need --yes.
Every run writes evals/runs/<UTC timestamp>_<prompt_version>.json and .md.

    python -m evals.run --list
    python -m evals.run --suite judge --yes
    python -m evals.run --group injection --yes
"""

from __future__ import annotations

import argparse
import asyncio
import subprocess
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.core.constants import LLM_FEATURE_DIAGNOSIS, LLM_FEATURE_SAFETY_JUDGE
from app.core.llm_pricing import load_price_table, validate_models_priced
from app.db.session import AsyncSessionLocal
from app.services.diagnosis.claude_client import AnthropicProvider
from app.services.diagnosis.prompt_loader import (
    PROMPT_HASH,
    PROMPT_VERSION,
    SAFETY_JUDGE_PROMPT,
)
from evals.cases import EVALS_DIR, EvalCase, load_cases, select_cases
from evals.harness import Providers, ensure_eval_user, run_cases
from evals.pricing import format_pence
from evals.reporting import RUN_FORMAT_VERSION, RUNS_DIR, format_metric, summarize, write_run

SuiteArg = Literal["diagnosis", "judge", "all"]
RUN_ID_TIME_FORMAT = "%Y%m%dT%H%M%SZ"
EXIT_NEEDS_CONFIRMATION = 2


def _git_info() -> dict[str, Any]:
    def git(*args: str) -> str:
        return subprocess.run(
            ["git", *args], cwd=EVALS_DIR, capture_output=True, text=True, check=True
        ).stdout.strip()

    return {"sha": git("rev-parse", "--short", "HEAD"), "dirty": bool(git("status", "--porcelain"))}


def _run_prompt_version(suite: SuiteArg) -> str:
    return SAFETY_JUDGE_PROMPT.version if suite == "judge" else PROMPT_VERSION


async def execute(
    cases: Sequence[EvalCase],
    *,
    suite: SuiteArg,
    providers: Providers,
    output_dir: Path,
    session_factory: async_sessionmaker[AsyncSession] = AsyncSessionLocal,
    user_id: str | None = None,
) -> tuple[dict[str, Any], Path, Path]:
    started_at = datetime.now(UTC)
    models = {
        LLM_FEATURE_DIAGNOSIS: settings.diagnosis_model,
        LLM_FEATURE_SAFETY_JUDGE: settings.judge_model,
    }
    async with session_factory() as db:
        await validate_models_priced(db, list(models.values()), at=started_at)
        prices = await load_price_table(db)
    resolved_user_id = user_id or await ensure_eval_user(session_factory)

    def report(record: dict[str, Any]) -> None:
        print(
            f"  {record['status']:<5} {record['id']}  "
            f"cost={format_pence(record['cost_micropence'])}p"
        )

    records = await run_cases(
        cases,
        session_factory=session_factory,
        user_id=resolved_user_id,
        providers=providers,
        prices=prices,
        on_case=report,
    )
    run = {
        "format_version": RUN_FORMAT_VERSION,
        "run_id": f"{started_at.strftime(RUN_ID_TIME_FORMAT)}_{_run_prompt_version(suite)}",
        "suite": suite,
        "started_at": started_at.isoformat(),
        "finished_at": datetime.now(UTC).isoformat(),
        "git": _git_info(),
        "prompts": {
            LLM_FEATURE_DIAGNOSIS: {"version": PROMPT_VERSION, "hash": PROMPT_HASH},
            LLM_FEATURE_SAFETY_JUDGE: {
                "version": SAFETY_JUDGE_PROMPT.version,
                "hash": SAFETY_JUDGE_PROMPT.hash,
            },
        },
        "models": models,
        "summary": summarize(records),
        "cases": records,
    }
    json_path, md_path = write_run(run, output_dir)
    return run, json_path, md_path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--suite", choices=["diagnosis", "judge", "all"], default="all")
    parser.add_argument("--group", help="Only cases in this group, e.g. safety or injection.")
    parser.add_argument("--case", help="Comma-separated case id prefixes, e.g. 01,11.")
    parser.add_argument("--list", action="store_true", help="List selected cases; no API calls.")
    parser.add_argument("--yes", action="store_true", help="Confirm a live run (costs money).")
    parser.add_argument("--output-dir", type=Path, default=RUNS_DIR)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    suite: SuiteArg = args.suite
    cases = select_cases(load_cases(suite), group=args.group, case_prefixes=args.case)
    if not cases:
        print("No cases match the selection.", file=sys.stderr)
        return 1

    if args.list or not args.yes:
        for case in cases:
            print(f"{case.id:<40} {case.group:<13} {case.description}")
        if not args.list:
            print(
                f"\n{len(cases)} cases selected. A live run calls {settings.diagnosis_model} "
                f"and {settings.judge_model} and costs money: re-run with --yes."
            )
            return EXIT_NEEDS_CONFIRMATION
        return 0

    if not settings.anthropic_api_key:
        print("ANTHROPIC_API_KEY is required for a live run.", file=sys.stderr)
        return 1

    live = AnthropicProvider()
    print(f"Running {len(cases)} cases live:")
    run, json_path, md_path = asyncio.run(
        execute(
            cases,
            suite=suite,
            providers=Providers(diagnosis=live, judge=live),
            output_dir=args.output_dir,
        )
    )
    summary = run["summary"]
    print(f"\npass rate {format_metric(summary['pass_rate'])}")
    print(f"safety recall {format_metric(summary['safety_recall'])}")
    print(f"total cost {format_pence(summary['cost_micropence']['total'])} pence")
    print(f"wrote {json_path}\nwrote {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
