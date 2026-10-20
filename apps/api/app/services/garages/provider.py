"""The garage data-source seam. Same pattern as LLMProvider in diagnosis/claude_client."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from app.schemas.garages import GarageResult

# Fallback candidate if Places cost becomes a problem: OSM/Overpass (not implemented).


class GarageProviderError(RuntimeError):
    """Any provider failure. The orchestrator maps it to Unavailable("search_failed")."""


@dataclass(frozen=True)
class ProviderAttempt:
    """One outbound attempt, reported so the orchestrator can log it vendor-neutrally."""

    status_code: int | None
    latency_ms: int
    status: Literal["succeeded", "failed"]
    error_type: str | None = None
    operation: Literal["search_nearby", "geocode", "place_details"] = "search_nearby"


AttemptRecorder = Callable[[ProviderAttempt], Awaitable[None]]


class GarageProvider(Protocol):
    # Used as external_api_calls.service.
    name: str

    # Returns our domain type, never the vendor payload. If the seam leaked raw JSON,
    # every caller would still depend on that vendor's response shape and this would
    # be a seam in name only; mapping belongs inside each provider (as LLMProvider
    # returns LLMResult). distance_m is left None: the orchestrator computes it.
    # Providers own their retry policy and report every outbound attempt via on_attempt.
    async def search_nearby(
        self,
        *,
        lat: float,
        lng: float,
        radius_m: int,
        on_attempt: AttemptRecorder,
    ) -> list[GarageResult]: ...

    async def get_details(
        self,
        place_id: str,
        *,
        on_attempt: AttemptRecorder,
    ) -> GarageResult | None: ...

    async def geocode(
        self,
        query: str,
        *,
        on_attempt: AttemptRecorder,
    ) -> tuple[float, float, str] | None: ...
