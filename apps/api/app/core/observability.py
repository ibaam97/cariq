# app/core/observability.py
import sentry_sdk
from app.core.config import settings  # your existing env loader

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