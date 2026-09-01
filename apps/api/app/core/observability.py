# app/core/observability.py
import logging
import re
from typing import Any

import logfire
import sentry_sdk
from fastapi import FastAPI

from app.core.config import settings  # your existing env loader

_logger = logging.getLogger(__name__)

# Sensitive keys whose values must never be recorded in traces.
_SENSITIVE_KEY_RE = re.compile(
    r"pass(word|wd)?|secret|token|authorization|api[-_]?key|access[-_]?key"
    r"|refresh|bearer|credential|jwt|otp|pin",
    re.IGNORECASE,
)
_REDACTED = "[redacted]"


def _redact(value: object) -> object:
    if isinstance(value, dict):
        return {
            key: (_REDACTED if _SENSITIVE_KEY_RE.search(str(key)) else _redact(val))
            for key, val in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact(item) for item in value]
    return value


def _request_attributes_mapper(request: object, attributes: dict[str, object]) -> dict[str, object]:
    return _redact(attributes)  # type: ignore[return-value]


def _scrub_callback(match: logfire.ScrubMatch) -> object | None:
    # Logfire scrubs values whose key/content matches sensitive patterns. The
    # FastAPI `db` dependency (an AsyncSession) trips the "session" pattern as a
    # benign false positive — keep it. We NEVER un-scrub real secrets: returning
    # None here falls through to default scrubbing, so password payloads and any
    # other sensitive values stay redacted.
    if (
        match.path == ("attributes", "fastapi.arguments.values", "db")
        and match.pattern_match.group(0) == "session"
    ):
        return object.__new__(object) if match.value is None else match.value
    return None


def init_logfire(app: FastAPI | None = None) -> None:
    # DEV-ONLY tracing. send_to_logfire="if-token-present" is the gate: with no
    # LOGFIRE_TOKEN in the env, Logfire is a no-op and prod stays clean. A dev
    # tracing tool must never prevent the API from starting, so every call here
    # is best-effort (same principle as the llm_calls logger).
    try:
        logfire.configure(
            token=settings.LOGFIRE_TOKEN,
            send_to_logfire="if-token-present",
            environment=settings.ENVIRONMENT,
            service_name="cariq-api",
            console=False,
            scrubbing=logfire.ScrubbingOptions(callback=_scrub_callback),
        )
        if app is not None:
            logfire.instrument_fastapi(
                app,
                capture_headers=True,
                request_attributes_mapper=_request_attributes_mapper,
            )
        logfire.instrument_pydantic()
        # capture_all records full bodies + headers; gate on CAPTURE_BODIES.
        if settings.CAPTURE_BODIES:
            logfire.instrument_httpx(capture_all=True)
        else:
            logfire.instrument_httpx()
        logfire.instrument_anthropic()
        logfire.instrument_sqlalchemy()
    except Exception:
        _logger.warning("init_logfire failed; continuing without Logfire", exc_info=True)

def init_sentry() -> None:
    if not settings.SENTRY_DSN:
        return  # no-op locally when DSN is unset
    sentry_sdk.init(
        dsn=settings.SENTRY_DSN,
        environment=settings.ENVIRONMENT,   # "local" | "staging" | "production"
        release=settings.GIT_SHA,           # set by Railway/CI so regressions map to a deploy
        traces_sample_rate=0.2,             # 20% perf traces; tune in prod
        send_default_pii=False,             # GDPR: no IPs, cookies, or user data
        before_send=_scrub,
    )

def _scrub(event: Any, hint: dict[str, Any]) -> Any:
    if not isinstance(event, dict):
        return event
    request = event.get("request")
    if isinstance(request, dict):
        headers = request.get("headers")
        if isinstance(headers, dict) and "Authorization" in headers:
            headers["Authorization"] = "[Filtered]"
    return event