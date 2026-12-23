from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol, cast
from uuid import UUID

from anthropic import AsyncAnthropic
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.llm_pricing import call_cost_pence
from app.services.diagnosis.llm_logging import record_llm_call
from app.services.diagnosis.prompt_loader import PROMPT_HASH, PROMPT_VERSION


@dataclass
class LLMResult:
    raw_text: str
    model: str
    input_tokens: int
    output_tokens: int
    provider_response_id: str | None
    stop_reason: str | None


class LLMProvider(Protocol):
    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
    ) -> LLMResult: ...


class AnthropicDiagnosisProvider:
    def __init__(
        self,
        *,
        client: Any | None = None,
        model: str | None = None,
        max_tokens: int = 1200,
        temperature: float = 0,
    ) -> None:
        self._client = client or AsyncAnthropic(api_key=settings.anthropic_api_key)
        self._model = model or settings.anthropic_diagnosis_model
        self._max_tokens = max_tokens
        self._temperature = temperature

    async def complete(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
    ) -> LLMResult:
        response = await self._client.messages.create(
            model=self._model,
            system=system,
            max_tokens=self._max_tokens,
            temperature=self._temperature,
            messages=cast(Any, messages),
        )

        usage = getattr(response, "usage", None)
        input_tokens = int(getattr(usage, "input_tokens", 0) or 0)
        output_tokens = int(getattr(usage, "output_tokens", 0) or 0)

        return LLMResult(
            raw_text=_extract_response_text(response),
            model=self._model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            provider_response_id=getattr(response, "id", None),
            stop_reason=getattr(response, "stop_reason", None),
        )


def _extract_response_text(response: Any) -> str:
    chunks: list[str] = []
    for block in getattr(response, "content", []):
        text = getattr(block, "text", None)
        if text:
            chunks.append(text)
    return "".join(chunks).strip()


async def call_diagnosis_model(
    *,
    db: AsyncSession,
    system: str,
    messages: list[dict[str, Any]],
    feature: str = "diagnosis",
    user_id: UUID | None = None,
    diagnosis_id: UUID | None = None,
    provider: LLMProvider | None = None,
    trace_id: str | None = None,
    prompt_version: str = PROMPT_VERSION,
    prompt_hash: str = PROMPT_HASH,
) -> LLMResult:
    """Single non-streaming diagnosis model call with finally-block llm_calls logging."""
    del diagnosis_id
    result, _ = await call_model_and_parse(
        db=db,
        system=system,
        messages=messages,
        parse=str,
        feature=feature,
        user_id=user_id,
        provider=provider,
        trace_id=trace_id,
        prompt_version=prompt_version,
        prompt_hash=prompt_hash,
    )
    return result


async def call_model_and_parse[T](
    *,
    db: AsyncSession,
    system: str,
    messages: list[dict[str, Any]],
    parse: Callable[[str], T],
    feature: str = "diagnosis",
    user_id: UUID | None = None,
    provider: LLMProvider | None = None,
    trace_id: str | None = None,
    prompt_version: str = PROMPT_VERSION,
    prompt_hash: str = PROMPT_HASH,
) -> tuple[LLMResult, T]:
    """One model call whose output is parsed inside the logged span.

    A pydantic ValidationError from ``parse`` is logged with status "parse_error"
    and re-raised, so llm_calls shows schema failures, not just transport failures.
    """
    resolved_provider = provider or AnthropicDiagnosisProvider()
    started_at = datetime.now(UTC)
    started = time.monotonic()

    provider_name = "anthropic"
    model_name = settings.anthropic_diagnosis_model
    input_tokens = 0
    output_tokens = 0
    cost_pence = 0
    status = "ok"
    error_type: str | None = None
    parsing = False

    try:
        result = await resolved_provider.complete(system=system, messages=messages)
        model_name = result.model
        input_tokens = result.input_tokens
        output_tokens = result.output_tokens
        cost_pence = await call_cost_pence(
            db, model_name, input_tokens, output_tokens, at=started_at
        )
        parsing = True
        return result, parse(result.raw_text)
    except Exception as exc:
        error_type = type(exc).__name__
        if parsing and isinstance(exc, ValidationError):
            status = "parse_error"
        elif isinstance(exc, (asyncio.TimeoutError, TimeoutError)):
            status = "timeout"
        else:
            status = "error"
        raise
    finally:
        latency_ms = int((time.monotonic() - started) * 1000)
        await record_llm_call(
            db,
            user_id=user_id,
            feature=feature,
            provider=provider_name,
            model=model_name,
            prompt_version=prompt_version,
            prompt_hash=prompt_hash,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_pence=cost_pence,
            latency_ms=latency_ms,
            status=status,
            error_type=error_type,
            trace_id=trace_id,
        )


async def call_claude_diagnosis(
    db: AsyncSession,
    *,
    user_id: UUID | None,
    feature: str,
    system_prompt: str,
    messages: list[dict[str, str]],
    prompt_version: str = PROMPT_VERSION,
    prompt_hash: str = PROMPT_HASH,
    model: str | None = None,
    anthropic_client: Any | None = None,
    trace_id: str | None = None,
    max_tokens: int = 1200,
    temperature: float = 0,
) -> LLMResult:
    provider = AnthropicDiagnosisProvider(
        client=anthropic_client,
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
    )

    return await call_diagnosis_model(
        db=db,
        system=system_prompt,
        messages=messages,
        feature=feature,
        user_id=user_id,
        provider=provider,
        trace_id=trace_id,
        prompt_version=prompt_version,
        prompt_hash=prompt_hash,
    )