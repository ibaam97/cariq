from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.diagnosis import CompleteTurn, DiagnosisTurn, GatheringTurn
from app.services.diagnosis.claude_client import LLMProvider, call_model_and_parse
from app.services.diagnosis.context import build_messages, build_system_prompt
from app.services.diagnosis.enforcement import (
    BudgetEnforcementError,
    apply_safety_filter,
    must_force_commit,
    should_close_for_redirects,
)
from app.services.diagnosis.outcome import Closed, ClosedReason, ModelTurn, Origin, TurnOutcome

_TURN_ADAPTER: TypeAdapter[DiagnosisTurn] = TypeAdapter(DiagnosisTurn)


@dataclass
class PipelineResult:
    outcome: TurnOutcome
    raw_text: str


def _parse_turn(raw_text: str) -> DiagnosisTurn:
    return _TURN_ADAPTER.validate_json(raw_text)


def _conversation_blob(history: list[dict[str, str]], new_user_message: str) -> str:
    chunks = [entry.get("content", "") for entry in history]
    chunks.append(new_user_message)
    return "\n".join(chunks)


def _finalize_complete_turn(
    *,
    turn: CompleteTurn,
    raw_text: str,
    conversation_text: str,
    origin: Origin,
) -> PipelineResult:
    filtered_result, escalated = apply_safety_filter(
        result=turn.result,
        conversation_text=conversation_text,
    )
    if escalated:
        safe_turn = CompleteTurn(phase="complete", result=filtered_result)
        return PipelineResult(
            outcome=ModelTurn(turn=safe_turn, origin=Origin.safety_escalated),
            raw_text=raw_text,
        )
    return PipelineResult(
        outcome=ModelTurn(turn=turn, origin=origin),
        raw_text=raw_text,
    )


async def _call_turn(
    *,
    db: AsyncSession,
    user_id: str,
    system_prompt: str,
    messages: list[dict[str, str]],
    provider: LLMProvider | None,
) -> tuple[DiagnosisTurn, str]:
    llm_result, turn = await call_model_and_parse(
        db=db,
        model=settings.diagnosis_model,
        system=system_prompt,
        messages=messages,
        parse=_parse_turn,
        user_id=UUID(user_id),
        feature="diagnosis",
        provider=provider,
    )
    return turn, llm_result.raw_text


async def run_diagnosis_turn(
    *,
    db: AsyncSession,
    user_id: str,
    history: list[dict[str, str]],
    new_user_message: str,
    car_context: str,
    user_context: str,
    questions_remaining: int,
    provider: LLMProvider | None = None,
) -> PipelineResult:
    system_prompt = build_system_prompt(car_context=car_context, user_context=user_context)
    messages = build_messages(
        history=history,
        new_user_message=new_user_message,
        questions_remaining=questions_remaining,
    )
    conversation_text = _conversation_blob(history=history, new_user_message=new_user_message)

    turn, raw_text = await _call_turn(
        db=db,
        user_id=user_id,
        system_prompt=system_prompt,
        messages=messages,
        provider=provider,
    )

    if (
        isinstance(turn, GatheringTurn)
        and turn.phase == "gathering"
        and turn.intent == "redirect"
    ):
        history_with_current = [*history, {"role": "assistant", "content": raw_text}]
        if should_close_for_redirects(history_with_current):
            return PipelineResult(outcome=Closed(reason=ClosedReason.off_topic), raw_text=raw_text)

    if isinstance(turn, CompleteTurn):
        return _finalize_complete_turn(
            turn=turn,
            raw_text=raw_text,
            conversation_text=conversation_text,
            origin=Origin.model,
        )

    if must_force_commit(turn, questions_remaining):
        forced_messages: list[dict[str, Any]] = [
            *messages,
            {"role": "assistant", "content": raw_text},
            {"role": "user", "content": "You have no questions left. Return phase=complete now."},
        ]
        forced_turn, forced_raw = await _call_turn(
            db=db,
            user_id=user_id,
            system_prompt=system_prompt,
            messages=forced_messages,
            provider=provider,
        )

        if not isinstance(forced_turn, CompleteTurn):
            raise BudgetEnforcementError("Forced commit did not return phase=complete")

        return _finalize_complete_turn(
            turn=forced_turn,
            raw_text=forced_raw,
            conversation_text=conversation_text,
            origin=Origin.budget_forced,
        )

    return PipelineResult(outcome=ModelTurn(turn=turn, origin=Origin.model), raw_text=raw_text)
