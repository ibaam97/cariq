from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.diagnosis import DiagnosisTurn


class Origin(StrEnum):
    model = "model"
    budget_forced = "budget_forced"
    safety_escalated = "safety_escalated"


class ClosedReason(StrEnum):
    off_topic = "off_topic"
    abandoned = "abandoned"


class ModelTurn(BaseModel):
    kind: Literal["model_turn"] = "model_turn"
    turn: DiagnosisTurn
    origin: Origin


class Closed(BaseModel):
    kind: Literal["closed"] = "closed"
    reason: ClosedReason


TurnOutcome = Annotated[ModelTurn | Closed, Field(discriminator="kind")]
