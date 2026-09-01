from __future__ import annotations

from typing import Any

from app.schemas.diagnosis import CompleteTurn, GatheringTurn
from app.services.diagnosis.outcome import Closed, ModelTurn, TurnOutcome


def outcome_to_event(outcome: TurnOutcome) -> tuple[str, dict[str, Any]]:
    if isinstance(outcome, Closed):
        return "closed", {"reason": outcome.reason.value}

    if isinstance(outcome, ModelTurn) and isinstance(outcome.turn, GatheringTurn):
        return (
            "question",
            {
                "message": outcome.turn.message,
                "intent": outcome.turn.intent.value,
            },
        )

    if isinstance(outcome, ModelTurn) and isinstance(outcome.turn, CompleteTurn):
        result_payload = outcome.turn.result.model_dump(mode="json")
        result_payload["origin"] = outcome.origin.value
        return "result", result_payload

    raise ValueError("Unsupported turn outcome for SSE mapping")