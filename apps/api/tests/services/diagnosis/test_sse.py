from __future__ import annotations

from app.schemas.diagnosis import (
    CompleteTurn,
    CostRange,
    DiagnosisResult,
    GatheringTurn,
)
from app.services.diagnosis.outcome import Closed, ClosedReason, ModelTurn, Origin
from app.services.diagnosis.sse import outcome_to_event


def _complete_result(*, diy_cost: CostRange | None) -> DiagnosisResult:
    return DiagnosisResult(
        likely_cause="Worn brake pads",
        confidence_pct=88,
        also_possible=[{"cause": "Warped rotor", "why": "Pedal vibration under braking"}],
        explanation_md="Primary signs indicate brake pad wear.",
        safety_critical=True,
        difficulty="professional_only",
        currency="GBP",
        diy_cost_pence=diy_cost,
        garage_cost_pence=CostRange(low=14000, high=22000),
        parts=[{"name": "Brake pads", "approx_cost_pence": 6500}],
        recommended_next_step="seek_professional_urgent",
    )


def test_outcome_to_event_maps_gathering_turn() -> None:
    event_name, payload = outcome_to_event(
        ModelTurn(
            turn=GatheringTurn(
                phase="gathering",
                intent="ask",
                message="When do you hear the noise?",
            ),
            origin=Origin.model,
        )
    )

    assert event_name == "question"
    assert payload == {
        "message": "When do you hear the noise?",
        "intent": "ask",
    }


def test_outcome_to_event_maps_complete_turn_with_origin_and_null_diy() -> None:
    event_name, payload = outcome_to_event(
        ModelTurn(
            turn=CompleteTurn(
                phase="complete",
                result=_complete_result(diy_cost=None),
            ),
            origin=Origin.safety_escalated,
        )
    )

    assert event_name == "result"
    assert payload["origin"] == "safety_escalated"
    assert payload["diy_cost_pence"] is None
    assert payload["garage_cost_pence"] == {"low": 14000, "high": 22000}


def test_outcome_to_event_maps_closed() -> None:
    event_name, payload = outcome_to_event(Closed(reason=ClosedReason.off_topic))

    assert event_name == "closed"
    assert payload == {"reason": "off_topic"}