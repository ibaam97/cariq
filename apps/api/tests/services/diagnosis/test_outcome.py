from __future__ import annotations

from pydantic import TypeAdapter

from app.services.diagnosis.outcome import ClosedReason, ModelTurn, Origin, TurnOutcome


def _gathering_turn_payload() -> dict:
    return {
        "phase": "gathering",
        "intent": "ask",
        "message": "When does the noise happen?",
    }


def test_turn_outcome_parses_model_turn_discriminator() -> None:
    adapter = TypeAdapter(TurnOutcome)

    parsed = adapter.validate_python(
        {
            "kind": "model_turn",
            "origin": "model",
            "turn": _gathering_turn_payload(),
        }
    )

    assert isinstance(parsed, ModelTurn)
    assert parsed.origin == Origin.model
    assert parsed.turn.phase == "gathering"


def test_turn_outcome_parses_closed_discriminator() -> None:
    adapter = TypeAdapter(TurnOutcome)

    parsed = adapter.validate_python(
        {
            "kind": "closed",
            "reason": "off_topic",
        }
    )

    assert parsed.kind == "closed"
    assert parsed.reason == ClosedReason.off_topic
