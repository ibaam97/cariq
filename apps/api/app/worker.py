from __future__ import annotations

from typing import Any

from arq import cron
from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings
from app.jobs.reminders import notify_reminder, scan_due_reminders
from app.core.observability import init_logfire, init_sentry
from app.jobs.health import health_check


async def startup(ctx: dict[str, Any]) -> None:
    # Create the engine once per worker process, not per job. Reusing one pool
    # avoids connection churn and event-loop binding issues across job runs.
    engine = create_async_engine(
        settings.database_url,
        echo=False,
        pool_pre_ping=True,
    )
    ctx["engine"] = engine
    ctx["sessionmaker"] = async_sessionmaker(
        engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    init_sentry()
    init_logfire()


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["engine"].dispose()


class WorkerSettings:
    functions = [health_check, notify_reminder]
    # Due dates are UTC and this run time avoids 1am-local reminders for UK/IE users.
    cron_jobs = [cron(scan_due_reminders, hour=8, minute=0)]
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    on_startup = startup
    on_shutdown = shutdown
    max_tries = 3
    job_timeout = 60