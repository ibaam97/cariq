from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Phase(StrEnum):
    gathering = "gathering"
    complete = "complete"


class Intent(StrEnum):
    ask = "ask"
    redirect = "redirect"


class Difficulty(StrEnum):
    easy = "easy"
    moderate = "moderate"
    advanced = "advanced"
    professional_only = "professional_only"


class Currency(StrEnum):
    GBP = "GBP"
    EUR = "EUR"


class NextStep(StrEnum):
    monitor = "monitor"
    diy_repair = "diy_repair"
    book_garage = "book_garage"
    seek_professional_urgent = "seek_professional_urgent"


class CostRange(BaseModel):
    low: int = Field(ge=0)
    high: int = Field(ge=0)

    @model_validator(mode="after")
    def validate_bounds(self) -> CostRange:
        if self.high < self.low:
            raise ValueError("rule failed: cost_range requires high >= low")
        return self


class AlsoPossible(BaseModel):
    cause: str = Field(min_length=1)
    why: str = Field(min_length=1)


class Part(BaseModel):
    name: str = Field(min_length=1)
    approx_cost_pence: int | None = Field(default=None, ge=0)


class DiagnosisResult(BaseModel):
    likely_cause: str = Field(min_length=1)
    confidence_pct: int = Field(ge=0, le=100)
    also_possible: list[AlsoPossible] = Field(max_length=3)
    explanation_md: str = Field(min_length=1)
    safety_critical: bool
    difficulty: Difficulty
    currency: Currency
    diy_cost_pence: CostRange | None
    garage_cost_pence: CostRange
    parts: list[Part]
    recommended_next_step: NextStep

    @model_validator(mode="after")
    def validate_internal_consistency(self) -> DiagnosisResult:
        if self.safety_critical:
            if self.difficulty != Difficulty.professional_only:
                raise ValueError(
                    "rule failed: safety_critical=true requires difficulty=professional_only"
                )
            if self.diy_cost_pence is not None:
                raise ValueError("rule failed: safety_critical=true requires diy_cost_pence=null")
            if self.recommended_next_step != NextStep.seek_professional_urgent:
                raise ValueError(
                    "rule failed: safety_critical=true requires "
                    "recommended_next_step=seek_professional_urgent"
                )

        if self.difficulty == Difficulty.professional_only and self.diy_cost_pence is not None:
            raise ValueError(
                "rule failed: difficulty=professional_only requires diy_cost_pence=null"
            )

        if self.recommended_next_step == NextStep.diy_repair:
            if self.difficulty not in {Difficulty.easy, Difficulty.moderate}:
                raise ValueError(
                    "rule failed: recommended_next_step=diy_repair requires "
                    "difficulty in {easy, moderate}"
                )
            if self.diy_cost_pence is None:
                raise ValueError(
                    "rule failed: recommended_next_step=diy_repair requires diy_cost_pence!=null"
                )

        repeated_cause = any(item.cause == self.likely_cause for item in self.also_possible)
        if repeated_cause:
            raise ValueError(
                "rule failed: also_possible causes must not repeat likely_cause"
            )

        return self


class GatheringTurn(BaseModel):
    phase: Literal["gathering"]
    intent: Intent
    message: str = Field(min_length=1)


class CompleteTurn(BaseModel):
    phase: Literal["complete"]
    result: DiagnosisResult


DiagnosisTurn = Annotated[GatheringTurn | CompleteTurn, Field(discriminator="phase")]


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: Literal["user", "assistant"]
    phase: str | None
    intent: str | None
    origin: str | None
    content: str
    created_at: datetime


class DiagnosisResultOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    origin: str
    likely_cause: str
    confidence_pct: int
    explanation_md: str
    safety_critical: bool
    difficulty: str
    currency: str
    recommended_next_step: str
    also_possible: list[dict[str, object]]
    parts: list[dict[str, object]]
    diy_cost_low_pence: int | None
    diy_cost_high_pence: int | None
    garage_cost_low_pence: int
    garage_cost_high_pence: int
    created_at: datetime


class DiagnosisStateOut(BaseModel):
    id: UUID
    status: Literal["active", "complete", "closed"]
    car_id: UUID | None
    car_make: str | None
    car_model: str | None
    car_year: int | None
    messages: list[MessageOut]
    result: DiagnosisResultOut | None


class UsageOut(BaseModel):
    month: str
    used: int
    # limit/remaining are null for Pro (unlimited); FREE_MONTHLY_QUOTA for free.
    limit: int | None
    remaining: int | None
    resets_on: str
    is_pro: bool


class DiagnosisListItemOut(BaseModel):
    id: UUID
    status: Literal["active", "complete", "closed"]
    likely_cause: str | None
    created_at: datetime
    car_id: UUID | None
    car_make: str | None
    car_model: str | None
    car_year: int | None


class HomeActiveOut(BaseModel):
    id: UUID
    last_message_preview: str | None
    questions_answered: int
    updated_at: datetime


class HomeRecentItemOut(BaseModel):
    id: UUID
    status: Literal["complete", "closed"]
    likely_cause: str | None
    safety_critical: bool
    created_at: datetime


class DiagnosisHomeOut(BaseModel):
    active: HomeActiveOut | None
    usage: UsageOut
    recent: list[HomeRecentItemOut]
