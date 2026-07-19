# app/core/observability.py
import logging

import logfire
import sentry_sdk

from app.core.config import settings  # your existing env loader

_logger = logging.getLogger(__name__)


def init_logfire(app) -> None:
    # DEV-ONLY tracing. send_to_logfire="if-token-present" is the gate: with no
    # LOGFIRE_TOKEN in the env, Logfire is a no-op and prod stays clean. A dev
    # tracing tool must never prevent the API from starting, so every call here
    # is best-effort (same principle as the llm_calls logger).
    try:
        logfire.configure(
            send_to_logfire="if-token-present",
            environment=settings.ENVIRONMENT,
            service_name="cariq-api",
            console=False,   # don't spam local stdout; view in the dashboard
        )
        logfire.instrument_fastapi(app)     # request spans (parsed+validated args)
        logfire.instrument_httpx()          # captures the Anthropic SDK's HTTP calls
        logfire.instrument_sqlalchemy()     # DB spans (see persist-before-emit)
        # logfire.instrument_pydantic()     # DO NOT enable: logs validation VALUES (PII)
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

def _scrub(event, hint):
    headers = event.get("request", {}).get("headers", {})
    if "Authorization" in headers:           # belt-and-braces if a token ever sneaks in
        headers["Authorization"] = "[Filtered]"
    return event