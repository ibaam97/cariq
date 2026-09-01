from __future__ import annotations

from typing import Any

import pytest

from app.jobs.health import health_check
from app.worker import WorkerSettings, shutdown, startup


def test_worker_settings_include_health_check_and_redis_settings() -> None:
    assert health_check in WorkerSettings.functions
    assert WorkerSettings.redis_settings.host == "localhost"
    assert WorkerSettings.redis_settings.port == 6379
    assert WorkerSettings.redis_settings.database == 0


@pytest.mark.asyncio
async def test_startup_sets_engine_and_sessionmaker_and_health_check_runs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ctx: dict[str, Any] = {}
    sentry_calls: list[str] = []
    logfire_calls: list[str] = []

    monkeypatch.setattr("app.worker.init_sentry", lambda: sentry_calls.append("sentry"))
    monkeypatch.setattr("app.worker.init_logfire", lambda: logfire_calls.append("logfire"))

    await startup(ctx)
    try:
        assert "engine" in ctx
        assert "sessionmaker" in ctx
        assert sentry_calls == ["sentry"]
        assert logfire_calls == ["logfire"]

        result = await health_check(ctx)

        assert result == {"ok": True}
    finally:
        await shutdown(ctx)