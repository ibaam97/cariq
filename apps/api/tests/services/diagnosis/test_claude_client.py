from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from datetime import UTC, datetime

import anthropic
import pytest
from pydantic import TypeAdapter, ValidationError

from app.core import llm_pricing
from app.core.llm_pricing import PriceRate, PriceTable
from app.schemas.diagnosis import DiagnosisTurn
from app.services.diagnosis import claude_client, llm_logging


@pytest.fixture(autouse=True)
def _cached_sonnet_price() -> Iterator[None]:
    # These tests use a no-op session, so serve prices from a primed cache.
    llm_pricing._cache.table = PriceTable(
        [("claude-sonnet-4-6", PriceRate(datetime(2026, 6, 26, tzinfo=UTC), 237, 1185))]
    )
    llm_pricing._cache.loaded_at_monotonic = time.monotonic()
    yield
    llm_pricing.clear_price_cache()


class _FakeMessagesClient:
    def __init__(self, response: object | None = None, error: Exception | None = None) -> None:
        self._response = response
        self._error = error
        self.last_kwargs: dict[str, object] = {}

    async def create(self, **kwargs: object) -> object:
        self.last_kwargs = kwargs
        if self._error is not None:
            raise self._error
        return self._response


class _FakeAnthropicClient:
    def __init__(self, response: object | None = None, error: Exception | None = None) -> None:
        self.messages = _FakeMessagesClient(response=response, error=error)


class _NoopSession:
    async def commit(self) -> None:  # pragma: no cover
        return None

    async def rollback(self) -> None:  # pragma: no cover
        return None

    def add(self, _: object) -> None:  # pragma: no cover
        return None


class _FakeProvider:
    def __init__(self, result: object | None = None, error: Exception | None = None) -> None:
        self._result = result
        self._error = error

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[dict],
        max_tokens: int,
        temperature: float | None,
        output_config: object | None,
    ) -> object:
        assert isinstance(model, str)
        assert isinstance(system, str)
        assert isinstance(messages, list)
        if self._error is not None:
            raise self._error
        return self._result


async def test_call_diagnosis_model_success_returns_raw_text_usage_and_logs_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    async def _fake_record_llm_call(*_: object, **kwargs: object) -> None:
        calls.append(dict(kwargs))

    monkeypatch.setattr(claude_client, "record_llm_call", _fake_record_llm_call)

    fake_result = claude_client.LLMResult(
        raw_text='{"phase":"gathering"}',
        model="claude-sonnet-4-6",
        input_tokens=1_000_000,
        output_tokens=1_000_000,
        provider_response_id="msg_test_123",
        stop_reason="end_turn",
    )

    result = await claude_client.call_diagnosis_model(
        db=_NoopSession(),
        model="claude-sonnet-4-6",
        system="system prompt",
        messages=[{"role": "user", "content": "My brakes are grinding."}],
        user_id=None,
        feature="diagnosis",
        provider=_FakeProvider(result=fake_result),
        trace_id="trace-1",
    )

    assert result.raw_text == '{"phase":"gathering"}'
    assert result.model == "claude-sonnet-4-6"
    assert result.input_tokens == 1_000_000
    assert result.output_tokens == 1_000_000
    assert result.provider_response_id == "msg_test_123"
    assert result.stop_reason == "end_turn"

    assert len(calls) == 1
    assert calls[0]["status"] == "ok"
    assert calls[0]["input_tokens"] == 1_000_000
    assert calls[0]["output_tokens"] == 1_000_000
    assert calls[0]["cost_micropence"] == 1_422_000_000


async def test_call_diagnosis_model_error_logs_once_and_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    async def _fake_record_llm_call(*_: object, **kwargs: object) -> None:
        calls.append(dict(kwargs))

    monkeypatch.setattr(claude_client, "record_llm_call", _fake_record_llm_call)

    with pytest.raises(RuntimeError, match="anthropic boom"):
        await claude_client.call_diagnosis_model(
            db=_NoopSession(),
            model="claude-sonnet-4-6",
            system="system prompt",
            messages=[{"role": "user", "content": "My brakes are grinding."}],
            user_id=None,
            feature="diagnosis",
            provider=_FakeProvider(error=RuntimeError("anthropic boom")),
            trace_id="trace-2",
        )

    assert len(calls) == 1
    assert calls[0]["status"] == "error"
    assert calls[0]["error_type"] == "RuntimeError"
    assert calls[0]["input_tokens"] == 0
    assert calls[0]["output_tokens"] == 0
    assert calls[0]["cost_micropence"] == 0


async def test_call_diagnosis_model_timeout_logs_timeout_and_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    async def _fake_record_llm_call(*_: object, **kwargs: object) -> None:
        calls.append(dict(kwargs))

    monkeypatch.setattr(claude_client, "record_llm_call", _fake_record_llm_call)

    with pytest.raises(asyncio.TimeoutError):
        await claude_client.call_diagnosis_model(
            db=_NoopSession(),
            model="claude-sonnet-4-6",
            system="system prompt",
            messages=[{"role": "user", "content": "My brakes are grinding."}],
            user_id=None,
            feature="diagnosis",
            provider=_FakeProvider(error=TimeoutError()),
            trace_id="trace-3",
        )

    assert len(calls) == 1
    assert calls[0]["status"] == "timeout"
    assert calls[0]["error_type"] == "TimeoutError"


async def test_call_diagnosis_model_ignores_logging_failure_on_success(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[Exception] = []

    def _capture_exception(exc: Exception) -> None:
        captured.append(exc)

    monkeypatch.setattr(llm_logging.sentry_sdk, "capture_exception", _capture_exception)

    class _FailingSession(_NoopSession):
        async def commit(self) -> None:
            raise RuntimeError("logging commit failed")

    result = await claude_client.call_diagnosis_model(
        db=_FailingSession(),
        model="claude-sonnet-4-6",
        system="system prompt",
        messages=[{"role": "user", "content": "My brakes are grinding."}],
        user_id=None,
        feature="diagnosis",
        provider=_FakeProvider(
            result=claude_client.LLMResult(
                raw_text='{"phase":"gathering"}',
                model="claude-sonnet-4-6",
                input_tokens=10,
                output_tokens=20,
                provider_response_id=None,
                stop_reason=None,
            )
        ),
    )

    assert result.raw_text == '{"phase":"gathering"}'
    assert len(captured) == 1
    assert isinstance(captured[0], RuntimeError)


async def test_call_diagnosis_model_ignores_logging_failure_on_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: list[Exception] = []

    def _capture_exception(exc: Exception) -> None:
        captured.append(exc)

    monkeypatch.setattr(llm_logging.sentry_sdk, "capture_exception", _capture_exception)

    class _FailingSession(_NoopSession):
        async def commit(self) -> None:
            raise RuntimeError("logging commit failed")

    with pytest.raises(RuntimeError, match="anthropic boom"):
        await claude_client.call_diagnosis_model(
            db=_FailingSession(),
            model="claude-sonnet-4-6",
            system="system prompt",
            messages=[{"role": "user", "content": "My brakes are grinding."}],
            user_id=None,
            feature="diagnosis",
            provider=_FakeProvider(error=RuntimeError("anthropic boom")),
        )

    assert len(captured) == 1
    assert isinstance(captured[0], RuntimeError)

async def test_call_model_and_parse_logs_parse_error_and_reraises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict[str, object]] = []

    async def _fake_record_llm_call(*_: object, **kwargs: object) -> None:
        calls.append(dict(kwargs))

    monkeypatch.setattr(claude_client, "record_llm_call", _fake_record_llm_call)

    malformed = claude_client.LLMResult(
        raw_text='{"phase":"not-a-phase"}',
        model="claude-sonnet-4-6",
        input_tokens=1_000_000,
        output_tokens=0,
        provider_response_id="msg_bad",
        stop_reason="end_turn",
    )

    with pytest.raises(ValidationError):
        await claude_client.call_model_and_parse(
            db=_NoopSession(),
            model="claude-sonnet-4-6",
            system="system prompt",
            messages=[{"role": "user", "content": "Engine light is on."}],
            parse=TypeAdapter(DiagnosisTurn).validate_json,
            provider=_FakeProvider(result=malformed),
        )

    assert len(calls) == 1
    assert calls[0]["status"] == "parse_error"
    assert calls[0]["error_type"] == "ValidationError"
    # The call itself succeeded, so its tokens and cost are still recorded.
    assert calls[0]["cost_micropence"] == 237_000_000


class _Usage:
    input_tokens = 10
    output_tokens = 5


class _TextBlock:
    text = "{}"


class _Response:
    id = "msg_1"
    stop_reason = "end_turn"
    usage = _Usage()
    content = [_TextBlock()]


@pytest.mark.parametrize(
    ("model", "temperature"),
    [("claude-sonnet-4-6", 0.0), ("claude-haiku-5-5", None)],
)
async def test_anthropic_provider_uses_per_call_model_and_optional_temperature(
    model: str, temperature: float | None
) -> None:
    client = _FakeAnthropicClient(response=_Response())
    provider = claude_client.AnthropicProvider(client=client)

    result = await provider.complete(
        model=model,
        system="system",
        messages=[{"role": "user", "content": "hi"}],
        max_tokens=256,
        temperature=temperature,
        output_config=None,
    )

    sent = client.messages.last_kwargs
    assert sent["output_config"] is anthropic.omit
    assert sent["model"] == model
    assert sent["max_tokens"] == 256
    if temperature is None:
        assert sent["temperature"] is anthropic.omit
    else:
        assert sent["temperature"] == temperature
    assert result.model == model
