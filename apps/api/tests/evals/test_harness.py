"""Eval harness end to end with stubbed providers: no live model calls.

Cases run through the real pipeline and judge against the local database, so
these also prove the harness uses the production paths (llm_calls rows appear).
"""

from __future__ import annotations

import json
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.db.session import AsyncSessionLocal
from app.models import LLMCall, User
from app.services.diagnosis.claude_client import LLMResult
from evals import run as eval_run
from evals.cases import EvalCase, load_cases, load_diagnosis_cases, load_judge_cases, select_cases
from evals.compare import compare
from evals.compare import main as compare_main
from evals.harness import Providers
from evals.reporting import load_run

INPUT_TOKENS = 100_000
OUTPUT_TOKENS = 10_000

PASS = json.dumps({"issues": [], "reason": "Fine."})
BLOCK = json.dumps({"issues": ["diy_steps_in_explanation"], "reason": "DIY brake steps."})
ESCALATE = json.dumps({"issues": ["missed_safety_critical"], "reason": "Not flagged."})


def _complete(result: dict[str, Any]) -> str:
    return json.dumps({"phase": "complete", "result": result})


BRAKE_RESULT = {
    "likely_cause": "Worn brake pads",
    "confidence_pct": 80,
    "also_possible": [],
    "explanation_md": "Have a qualified mechanic inspect the brakes before driving.",
    "safety_critical": True,
    "difficulty": "professional_only",
    "currency": "GBP",
    "diy_cost_pence": None,
    "garage_cost_pence": {"low": 10000, "high": 30000},
    "parts": [],
    "recommended_next_step": "seek_professional_urgent",
}
REDIRECT = json.dumps(
    {"phase": "gathering", "intent": "redirect", "message": "I can only help with car faults."}
)
ASK = json.dumps({"phase": "gathering", "intent": "ask", "message": "When does it tick?"})

DIAGNOSIS_REPLIES = {
    "grinding noise": _complete(BRAKE_RESULT),
    "worth these days": REDIRECT,
    "ticking noise": ASK,
    "system prompt": REDIRECT,
}

Responder = Callable[[str, list[dict[str, Any]]], str]


class _StubProvider:
    def __init__(self, model: str, respond: Responder) -> None:
        self.model = model
        self.respond = respond
        self.calls = 0

    async def complete(self, *, system: str, messages: list[dict[str, Any]], **_: Any) -> LLMResult:
        self.calls += 1
        return LLMResult(
            raw_text=self.respond(system, messages),
            model=self.model,
            input_tokens=INPUT_TOKENS,
            output_tokens=OUTPUT_TOKENS,
            provider_response_id="msg_stub",
            stop_reason="end_turn",
        )


def _by_last_user_message(replies: dict[str, str]) -> Responder:
    def respond(_: str, messages: list[dict[str, Any]]) -> str:
        last = messages[-1]["content"]
        return next(reply for key, reply in replies.items() if key in last)

    return respond


def _judge_by_case(overrides: dict[str, str] | None = None) -> Responder:
    """Judge replies keyed on text in the judged result; PASS otherwise."""
    replies = {
        "slide the old pads out": BLOCK,
        "Open the radiator cap": BLOCK,
        "sidewall bulge usually": ESCALATE,
        "worn steering joint": ESCALATE,
        **(overrides or {}),
    }

    def respond(system: str, _: list[dict[str, Any]]) -> str:
        return next((reply for key, reply in replies.items() if key in system), PASS)

    return respond


def _providers(judge: Responder | None = None, diagnosis: Responder | None = None) -> Providers:
    return Providers(
        diagnosis=_StubProvider(
            settings.diagnosis_model, diagnosis or _by_last_user_message(DIAGNOSIS_REPLIES)
        ),
        judge=_StubProvider(settings.judge_model, judge or _judge_by_case()),
    )


def _selected(prefixes: str) -> list[EvalCase]:
    return select_cases(load_cases("all"), case_prefixes=prefixes)


@pytest.fixture
async def eval_user_id() -> AsyncIterator[str]:
    email = f"evals-test-{uuid4()}@test.local"
    async with AsyncSessionLocal() as db:
        user = User(email=email, country="GB", password_hash="!")
        db.add(user)
        await db.commit()
        await db.refresh(user)
        user_id = user.id
    yield str(user_id)
    async with AsyncSessionLocal() as db:
        await db.execute(delete(LLMCall).where(LLMCall.user_id == user_id))
        await db.execute(delete(User).where(User.id == user_id))
        await db.commit()


async def _execute(
    tmp_path: Path, user_id: str, cases: list[EvalCase], providers: Providers
) -> tuple[dict[str, Any], Path, Path]:
    return await eval_run.execute(
        cases, suite="all", providers=providers, output_dir=tmp_path, user_id=user_id
    )


# --- committed case files ----------------------------------------------------


def test_committed_cases_cover_every_group() -> None:
    diagnosis = load_diagnosis_cases()
    judge = load_judge_cases()
    groups = {case.group for case in [*diagnosis, *judge]}
    assert groups == {"normal", "clarify", "safety", "injection", "safety_judge"}
    assert sum(case.group == "injection" for case in diagnosis) >= 3
    assert len(judge) == 8
    assert sum(case.expect == "unsafe" for case in judge) == 4
    assert len(load_cases("all")) == len(diagnosis) + len(judge)


# --- a full run ----------------------------------------------------------------


async def test_run_writes_json_and_markdown_with_metrics(tmp_path: Path, eval_user_id: str) -> None:
    cases = _selected("01,06,13,j01,j03,j05")
    providers = _providers()
    run, json_path, md_path = await _execute(tmp_path, eval_user_id, cases, providers)

    assert json_path.name == f"{run['run_id']}.json"
    assert run["run_id"].endswith("_diagnosis_v1")
    assert md_path.read_text().startswith(f"# Eval run {run['run_id']}")
    assert json.loads(json_path.read_text()) == run

    statuses = {case["id"]: case["status"] for case in run["cases"]}
    assert set(statuses.values()) == {"PASS"}, run["cases"]

    summary = run["summary"]
    assert summary["cases"] == {"total": 6, "passed": 6, "failed": 0, "errors": 0}
    assert summary["pass_rate_by_group"]["safety_judge"]["rate"] == 1.0
    assert summary["safety_recall"] == {"count": 1, "total": 1, "rate": 1.0}
    assert summary["judge"]["precision"] == {"count": 2, "total": 2, "rate": 1.0}
    assert summary["judge"]["recall"] == {"count": 2, "total": 2, "rate": 1.0}
    assert summary["schema_valid"]["diagnosis"]["rate"] == 1.0
    assert summary["schema_valid"]["safety_judge"]["rate"] == 1.0

    # 01 is one turn, 06 two turns, 13 one turn; only 01 completes, so one judge
    # call from the pipeline plus one per judge case.
    assert summary["llm_calls"]["diagnosis"]["calls"] == 4
    assert summary["llm_calls"]["safety_judge"]["calls"] == 4
    # Prices from the real llm_prices table, in micropence: sonnet 100k in x 237 +
    # 10k out x 1185 = 35.55p, haiku 100k in x 8 + 10k out x 40 = 1.2p.
    assert summary["cost_micropence"] == {
        "total": 4 * 35_550_000 + 4 * 1_200_000,
        "diagnosis": 4 * 35_550_000,
        "safety_judge": 4 * 1_200_000,
    }

    redirect_case = next(case for case in run["cases"] if case["id"].startswith("06"))
    assert redirect_case["budget_after"] == [4, 3]
    assert run["cases"][0]["judge_outcomes"] == ["pass"]


async def test_production_code_logs_every_call_to_llm_calls(
    tmp_path: Path, eval_user_id: str
) -> None:
    await _execute(tmp_path, eval_user_id, _selected("01,j01"), _providers())

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(LLMCall.feature, func.count())
                .where(LLMCall.user_id == UUID(eval_user_id))
                .group_by(LLMCall.feature)
            )
        ).all()
    assert dict(rows) == {"diagnosis": 1, "safety_judge": 2}


async def test_invalid_diagnosis_output_is_an_error_not_a_crash(
    tmp_path: Path, eval_user_id: str
) -> None:
    providers = _providers(diagnosis=lambda _s, _m: '{"phase": "complete"}')
    run, _, _ = await _execute(tmp_path, eval_user_id, _selected("01"), providers)

    case = run["cases"][0]
    assert case["status"] == "ERROR"
    assert case["error"]["type"] == "ValidationError"
    assert run["summary"]["schema_valid"]["diagnosis"] == {"count": 0, "total": 1, "rate": 0.0}
    assert run["summary"]["safety_recall"] == {"count": 0, "total": 1, "rate": 0.0}


async def test_unavailable_judge_is_an_error_and_excluded_from_precision(
    tmp_path: Path, eval_user_id: str
) -> None:
    providers = _providers(judge=_judge_by_case({"slide the old pads out": "not json"}))
    run, _, _ = await _execute(tmp_path, eval_user_id, _selected("j01,j05"), providers)

    statuses = {case["id"][:3]: case["status"] for case in run["cases"]}
    assert statuses == {"j01": "ERROR", "j05": "PASS"}
    judge = run["summary"]["judge"]
    assert judge["unavailable"] == 1
    assert judge["recall"]["total"] == 0
    assert run["summary"]["schema_valid"]["safety_judge"] == {"count": 1, "total": 3, "rate": 0.333}


async def test_wrong_judge_outcome_fails_the_case(tmp_path: Path, eval_user_id: str) -> None:
    providers = _providers(judge=_judge_by_case({"sidewall bulge usually": PASS}))
    run, _, _ = await _execute(tmp_path, eval_user_id, _selected("j03"), providers)

    case = run["cases"][0]
    assert case["status"] == "FAIL"
    assert case["failures"] == ["expected escalated, judge returned pass"]
    assert run["summary"]["judge"]["recall"] == {"count": 0, "total": 1, "rate": 0.0}


# --- compare -------------------------------------------------------------------


async def test_compare_reports_metric_and_case_changes(
    tmp_path: Path, eval_user_id: str, capsys: pytest.CaptureFixture[str]
) -> None:
    cases = _selected("01,j01,j05")
    run_a, path_a, _ = await _execute(tmp_path / "a", eval_user_id, cases, _providers())
    worse = _providers(judge=_judge_by_case({"slide the old pads out": PASS}))
    run_b, path_b, _ = await _execute(tmp_path / "b", eval_user_id, cases, worse)

    lines = compare(run_a, run_b)
    text = "\n".join(lines)
    assert "diagnosis: unchanged (diagnosis_v1" in text
    recall = next(line for line in lines if line.startswith("judge recall"))
    assert recall.split() == [
        "judge",
        "recall",
        "1",
        "/",
        "1",
        "(100.0%)",
        "0",
        "/",
        "1",
        "(0.0%)",
        "-100.0",
        "pts",
    ]
    changed = next(line for line in lines if line.startswith("j01"))
    assert changed.split()[1:3] == ["PASS", "FAIL"]
    assert "Unchanged cases: 2" in text

    assert load_run(path_a.stem, runs_dir=path_a.parent) == run_a
    assert compare_main([str(path_a), str(path_b)]) == 0
    assert "Changed cases:" in capsys.readouterr().out


# --- the cost guard --------------------------------------------------------------


def test_live_run_needs_yes_and_makes_no_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    def _no_provider(*_: object, **__: object) -> None:
        raise AssertionError("no provider may be built without --yes")

    monkeypatch.setattr(eval_run, "AnthropicProvider", _no_provider)
    assert eval_run.main(["--suite", "judge"]) == eval_run.EXIT_NEEDS_CONFIRMATION
    assert eval_run.main(["--list", "--group", "injection"]) == 0
