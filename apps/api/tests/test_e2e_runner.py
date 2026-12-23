from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import pytest

from scripts import e2e_ios as runner


@pytest.mark.parametrize("url", [
    "postgresql://postgres:password@db.example.com:5432/postgres",
    "postgresql://postgres:password@127.0.0.1:5432/cariq",
    "postgresql://postgres:password@127.0.0.1:5432/postgres?host=db.example.com",
    "sqlite:///postgres",
])
def test_admin_url_rejects_remote_or_application_databases(url: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        runner.local_admin_url(url)


def test_environment_never_inherits_live_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://production/cariq")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "live-key")
    monkeypatch.setenv("GOOGLE_PLACES_ENABLED", "true")
    monkeypatch.setenv("MOTORCHECK_ENABLED", "true")
    monkeypatch.setenv("SENTRY_DSN", "live-dsn")
    monkeypatch.setenv("EXPO_PUBLIC_SENTRY_DSN", "live-mobile-dsn")
    monkeypatch.setenv("LOGFIRE_TOKEN", "live-logfire")
    env = runner.test_environment("postgresql+asyncpg://localhost/cariq_e2e_unique")
    assert env["DATABASE_URL"].endswith("/cariq_e2e_unique")
    assert env["ANTHROPIC_API_KEY"] == ""
    assert env["OPENAI_API_KEY"] == ""
    assert env["R2_SECRET_KEY"] == ""
    # Places is on only in fixture mode with no key: no network call, no spend.
    assert env["GOOGLE_PLACES_ENABLED"] == "true"
    assert env["GOOGLE_PLACES_USE_FIXTURE"] == "true"
    assert env["GOOGLE_PLACES_API_KEY"] == ""
    assert env["MOTORCHECK_ENABLED"] == "false"
    assert env["DAILY_LLM_BUDGET_PENCE"] == "0"
    assert env["SENTRY_DSN"] == env["LOGFIRE_TOKEN"] == env["EXPO_PUBLIC_SENTRY_DSN"] == ""
    assert env["JWT_SECRET"] != runner.test_environment(env["DATABASE_URL"])["JWT_SECRET"]


@pytest.mark.parametrize("fail_inside", [False, True])
def test_database_uses_unique_name_and_drops_only_its_own(
    monkeypatch: pytest.MonkeyPatch, fail_inside: bool,
) -> None:
    command = AsyncMock()
    monkeypatch.setattr(runner, "database_command", command)
    admin = "postgresql://runner@127.0.0.1:5432/postgres"

    def exercise() -> None:
        with runner.test_database(admin) as url:
            assert "/cariq_e2e_" in url
            assert url.startswith("postgresql+asyncpg://")
            if fail_inside:
                raise RuntimeError("test failure")

    if fail_inside:
        with pytest.raises(RuntimeError, match="test failure"):
            exercise()
    else:
        exercise()
    commands = [call.args[1] for call in command.call_args_list]
    assert commands[0] == "SELECT 1"
    database_name = commands[1].split('"')[1]
    assert database_name.startswith("cariq_e2e_")
    assert commands == [
        "SELECT 1", f'CREATE DATABASE "{database_name}"',
        f'DROP DATABASE "{database_name}" WITH (FORCE)',
    ]


def test_no_drop_when_database_creation_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    command = AsyncMock(side_effect=[None, RuntimeError("cannot create")])
    monkeypatch.setattr(runner, "database_command", command)
    with (
        pytest.raises(RuntimeError, match="cannot create"),
        runner.test_database("postgresql://runner@localhost/postgres"),
    ):
        pytest.fail("Must not yield an uncreated database")
    assert len(command.call_args_list) == 2


def test_owned_docker_container_is_removed_after_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    commands = Mock()
    removed = Mock(return_value=subprocess.CompletedProcess([], 0, "", ""))
    monkeypatch.setattr(runner, "run", commands)
    monkeypatch.setattr(runner.subprocess, "check_output", Mock(return_value="127.0.0.1:54321\n"))
    monkeypatch.setattr(runner.subprocess, "run", removed)
    monkeypatch.setattr(runner, "database_command", AsyncMock())
    with pytest.raises(RuntimeError, match="UI failed"), runner.test_database(None):
        raise RuntimeError("UI failed")
    container_command = commands.call_args_list[0].args[0]
    container_name = container_command[container_command.index("--name") + 1]
    assert container_name.startswith("cariq-e2e-")
    assert removed.call_args.args[0] == ["docker", "rm", "--force", container_name]


def test_runner_records_failure_and_exits_database_context(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    cleaned = []

    @contextmanager
    def database(admin_url: str | None) -> Iterator[str]:
        try:
            yield "postgresql+asyncpg://localhost/cariq_e2e_test"
        finally:
            cleaned.append(True)

    monkeypatch.setattr(runner, "MOBILE_DIR", tmp_path)
    monkeypatch.setattr(runner, "preflight", Mock())
    monkeypatch.setattr(runner, "test_database", database)
    monkeypatch.setattr(runner, "run", Mock(side_effect=RuntimeError("migration failed")))
    monkeypatch.setattr(runner.sys, "argv", ["e2e_ios", "--api-only"])
    with pytest.raises(RuntimeError, match="migration failed"):
        runner.main()
    assert cleaned == [True]
    results = list(tmp_path.glob(".e2e-artifacts/*/result.json"))
    assert len(results) == 1
    assert '"status": "FAIL"' in results[0].read_text()
    assert '"native_ui_status": "SKIPPED"' in results[0].read_text()


def test_preflight_fails_before_any_database_setup(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("E2E_POSTGRES_URL", raising=False)
    monkeypatch.setattr(runner.shutil, "which", Mock(return_value=None))
    with pytest.raises(RuntimeError, match="docker"):
        runner.preflight(api_only=True)
    assert os.environ.get("E2E_POSTGRES_URL") is None


def test_api_process_stops_when_readiness_fails(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
) -> None:
    process = Mock()
    process.poll.return_value = 1
    monkeypatch.setattr(runner.subprocess, "Popen", Mock(return_value=process))
    with (
        tmp_path.joinpath("api.log").open("w") as log,
        pytest.raises(RuntimeError, match="startup"),
        runner.api_server({}, log),
    ):
        pytest.fail("Must not use an API that exited")
    process.terminate.assert_called_once()
    process.wait.assert_called_once_with(timeout=runner.STOP_TIMEOUT_SECONDS)


def test_database_connection_closes_when_sql_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = Mock()
    connection.execute = AsyncMock(side_effect=RuntimeError("SQL failed"))
    connection.close = AsyncMock()
    monkeypatch.setattr(runner.asyncpg, "connect", AsyncMock(return_value=connection))
    with pytest.raises(RuntimeError, match="SQL failed"):
        runner.asyncio.run(runner.database_command("postgresql://localhost/postgres", "SELECT 1"))
    connection.close.assert_awaited_once()
