"""Run the native app against a disposable, real API and PostgreSQL database."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TextIO
from uuid import uuid4

import asyncpg
import httpx
from pydantic import TypeAdapter
from sqlalchemy.engine import make_url

from app.schemas.auth import TokenPair, UserRead
from app.schemas.cars import CarRead
from app.schemas.garages import GarageSearchResponse
from app.schemas.maintenance import MaintenanceEventRead, MaintenanceScheduleRead

API_DIR = Path(__file__).resolve().parents[1]
MOBILE_DIR = API_DIR.parent / "mobile"
STARTUP_TIMEOUT_SECONDS = 60
STOP_TIMEOUT_SECONDS = 10
POLL_SECONDS = 0.25
CAR_LIST = TypeAdapter(list[CarRead])
SCHEDULE_LIST = TypeAdapter(list[MaintenanceScheduleRead])
EVENT_LIST = TypeAdapter(list[MaintenanceEventRead])
# Garage journey: the simulator is placed in central Dublin and the API serves the
# committed Places fixture (tests/fixtures/places_nearby_garages.json), whose nearest
# garage to this point is "Example Garage 13" (about 285 m away).
GARAGE_SEARCH_LAT = 53.3498
GARAGE_SEARCH_LNG = -6.2603
FIXTURE_GARAGE_COUNT = 20
FIXTURE_NEAREST_GARAGE = "Example Garage 13"


def run(command: list[str], *, env: dict[str, str] | None = None) -> None:
    subprocess.run(command, cwd=API_DIR, env=env, check=True)


def test_environment(database_url: str) -> dict[str, str]:
    """Override every API setting that could inherit local data or paid services."""
    return {
        **os.environ,
        "DATABASE_URL": database_url,
        "REDIS_URL": "redis://127.0.0.1:1",
        "JWT_SECRET": secrets.token_urlsafe(64),
        "JWT_ALGORITHM": "HS256",
        "ACCESS_TOKEN_TTL_MINUTES": "60",
        "REFRESH_TOKEN_TTL_DAYS": "1",
        "ANTHROPIC_API_KEY": "",
        "DIAGNOSIS_MODEL": "claude-sonnet-4-6",
        "JUDGE_MODEL": "claude-haiku-5-5",
        "OPENAI_API_KEY": "",
        "R2_ACCOUNT_ID": "",
        "R2_ACCESS_KEY": "",
        "R2_SECRET_KEY": "",
        "R2_BUCKET": "cariq-e2e",
        "DVLA_API_KEY": "",
        # Enabled only in fixture mode: searches read the committed fixture and make
        # no network call, so there is no Places spend and no key is needed.
        "GOOGLE_PLACES_ENABLED": "true",
        "GOOGLE_PLACES_USE_FIXTURE": "true",
        "GOOGLE_PLACES_API_KEY": "",
        "MOTORCHECK_ENABLED": "false",
        "MOTORCHECK_USE_FIXTURE": "true",
        "MOTORCHECK_USERNAME": "",
        "MOTORCHECK_API_KEY": "",
        "MOTORCHECK_GLOBAL_CAP": "0",
        "MOTORCHECK_PER_USER_CAP": "0",
        "DAILY_LLM_BUDGET_PENCE": "0",
        "CORS_ORIGINS": "[]",
        "SENTRY_DSN": "",
        "LOGFIRE_TOKEN": "",
        "CAPTURE_BODIES": "false",
        "ENVIRONMENT": "test",
        "EXPO_PUBLIC_ENV": "test",
        "EXPO_PUBLIC_SENTRY_DSN": "",
        "SENTRY_DISABLE_AUTO_UPLOAD": "true",
    }


def local_admin_url(value: str) -> str:
    url = make_url(value)
    if (
        url.drivername not in {"postgresql", "postgresql+asyncpg"}
        or url.host not in {"127.0.0.1", "localhost", "::1"}
        or url.database != "postgres"
        or url.query
    ):
        raise ValueError("E2E_POSTGRES_URL must target a loopback PostgreSQL /postgres database")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


async def database_command(admin_url: str, command: str) -> None:
    connection = await asyncpg.connect(admin_url, timeout=STOP_TIMEOUT_SECONDS)
    try:
        await connection.execute(command)
    finally:
        await connection.close()


@contextmanager
def test_database(admin_url: str | None) -> Iterator[str]:
    name = f"cariq_e2e_{uuid4().hex}"
    container = f"cariq-e2e-{uuid4().hex}"
    owns_container = admin_url is None
    created = False
    try:
        if admin_url is None:
            subprocess.run(
                ["docker", "info"], check=True, stdout=subprocess.DEVNULL,
            )
            password = secrets.token_urlsafe(24)
            run([
                "docker", "run", "--detach", "--name", container,
                "--publish", "127.0.0.1::5432",
                "--env", f"POSTGRES_PASSWORD={password}",
                "--tmpfs", "/var/lib/postgresql/data",
                "postgres:16-alpine",
            ])
            published = subprocess.check_output(
                ["docker", "port", container, "5432/tcp"], text=True,
            ).strip()
            port = int(published.rsplit(":", 1)[1])
            admin_url = f"postgresql://postgres:{password}@127.0.0.1:{port}/postgres"
        admin_url = local_admin_url(admin_url)
        deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
        while True:
            try:
                asyncio.run(database_command(admin_url, "SELECT 1"))
                break
            except (OSError, asyncpg.CannotConnectNowError):
                if time.monotonic() >= deadline:
                    raise TimeoutError("E2E PostgreSQL did not become ready") from None
                time.sleep(POLL_SECONDS)
        asyncio.run(database_command(admin_url, f'CREATE DATABASE "{name}"'))
        created = True
        print(f"Created disposable database {name}", flush=True)
        yield make_url(admin_url).set(
            drivername="postgresql+asyncpg", database=name,
        ).render_as_string(hide_password=False)
    finally:
        if owns_container:
            # Only the uniquely named container owned by this run is removed.
            result = subprocess.run(
                ["docker", "rm", "--force", container], capture_output=True, text=True,
            )
            if result.returncode != 0 and "No such container" not in result.stderr:
                raise RuntimeError(f"E2E container cleanup failed: {result.stderr}")
        elif created:
            assert admin_url is not None
            asyncio.run(database_command(admin_url, f'DROP DATABASE "{name}" WITH (FORCE)'))
        print("Disposable database cleanup finished.", flush=True)


@contextmanager
def api_server(env: dict[str, str], log: TextIO) -> Iterator[str]:
    # Keep the port reserved until Uvicorn inherits it, avoiding a port-selection race.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--fd", str(listener.fileno())],
            cwd=API_DIR, env=env, stdout=log, stderr=subprocess.STDOUT,
            pass_fds=(listener.fileno(),),
        )
        try:
            base_url = f"http://127.0.0.1:{port}"
            deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
            with httpx.Client(base_url=base_url, timeout=2, trust_env=False) as client:
                while True:
                    if process.poll() is not None:
                        raise RuntimeError("E2E API exited during startup; see api.log")
                    try:
                        response = client.get("/health")
                        if response.status_code == 200 and response.json() == {"status": "ok"}:
                            break
                    except httpx.TransportError:
                        pass  # Expected only while the server is starting, bounded by the deadline.
                    if time.monotonic() >= deadline:
                        raise TimeoutError("E2E API startup timed out; see api.log")
                    time.sleep(POLL_SECONDS)
            print(f"Real API ready at {base_url}", flush=True)
            yield base_url
        finally:
            process.terminate()
            try:
                process.wait(timeout=STOP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@dataclass(frozen=True)
class Fixtures:
    signup_email: str
    login_email: str
    maintenance_email: str
    garage_email: str
    password: str
    login_car: CarRead
    maintenance_car: CarRead
    schedule: MaintenanceScheduleRead

    def maestro_env(self) -> dict[str, str]:
        return {
            "E2E_SIGNUP_EMAIL": self.signup_email,
            "E2E_LOGIN_EMAIL": self.login_email,
            "E2E_MAINTENANCE_EMAIL": self.maintenance_email,
            "E2E_GARAGE_EMAIL": self.garage_email,
            "E2E_GARAGE_LAT": str(GARAGE_SEARCH_LAT),
            "E2E_GARAGE_LNG": str(GARAGE_SEARCH_LNG),
            "E2E_PASSWORD": self.password,
        }


def login(client: httpx.Client, email: str, password: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"email": email, "password": password})
    response.raise_for_status()
    tokens = TokenPair.model_validate(response.json())
    return {"Authorization": f"Bearer {tokens.access_token}"}


def seed_fixtures(client: httpx.Client) -> Fixtures:
    suffix = uuid4().hex
    password = secrets.token_urlsafe(24)
    cars: dict[str, CarRead] = {}
    schedule: MaintenanceScheduleRead | None = None
    for role in ("login", "maintenance", "garage"):
        email = f"{role}-{suffix}@example.com"
        response = client.post(
            "/auth/signup", json={"email": email, "password": password, "country": "GB"},
        )
        response.raise_for_status()
        headers = login(client, email, password)
        response = client.post("/cars", headers=headers, json={
            "make": "Toyota", "model": "Corolla", "year": 2020,
            "fuel_type": "petrol", "mileage": 45000,
        })
        response.raise_for_status()
        car = CarRead.model_validate(response.json())
        cars[role] = car
        if role == "maintenance":
            response = client.post(f"/cars/{car.id}/maintenance", headers=headers, json={
                "type": "oil_change", "known_next_due_date": date.today().isoformat(),
            })
            response.raise_for_status()
            schedule = MaintenanceScheduleRead.model_validate(response.json())
    assert schedule is not None
    return Fixtures(
        signup_email=f"signup-{suffix}@example.com",
        login_email=f"login-{suffix}@example.com",
        maintenance_email=f"maintenance-{suffix}@example.com",
        garage_email=f"garage-{suffix}@example.com",
        password=password,
        login_car=cars["login"],
        maintenance_car=cars["maintenance"],
        schedule=schedule,
    )


def verify_garage_search(client: httpx.Client, fixtures: Fixtures) -> None:
    """The search the garage journey makes, through the real endpoint in fixture mode."""
    headers = login(client, fixtures.garage_email, fixtures.password)
    response = client.post("/garages/search", headers=headers, json={
        "lat": GARAGE_SEARCH_LAT, "lng": GARAGE_SEARCH_LNG,
    })
    response.raise_for_status()
    result = GarageSearchResponse.model_validate(response.json())
    assert len(result.garages) == FIXTURE_GARAGE_COUNT
    assert result.garages[0].name == FIXTURE_NEAREST_GARAGE
    distances = [garage.distance_m for garage in result.garages if garage.distance_m is not None]
    assert len(distances) == FIXTURE_GARAGE_COUNT, "Every fixture garage has a distance"
    assert distances == sorted(distances), "Garages must be ordered nearest first"
    response = client.post("/garages/search", headers=headers, json={"query": "Rathmines"})
    assert response.status_code == 404, "Fixture mode geocodes no typed area"
    assert client.post("/garages/search", json={
        "lat": GARAGE_SEARCH_LAT, "lng": GARAGE_SEARCH_LNG,
    }).status_code == 401


def verify_fixtures(client: httpx.Client, fixtures: Fixtures, *, api_only: bool) -> None:
    """Read back UI writes through authenticated API endpoints, never direct ORM queries."""
    if not api_only:
        headers = login(client, fixtures.signup_email, fixtures.password)
        response = client.get("/auth/me", headers=headers)
        response.raise_for_status()
        user = UserRead.model_validate(response.json())
        assert user.email == fixtures.signup_email and user.country == "GB"
        response = client.get("/cars", headers=headers)
        response.raise_for_status()
        cars = CAR_LIST.validate_python(response.json())
        assert len(cars) == 1, "Signup journey must create exactly one car"
        car = cars[0]
        assert (car.make, car.model, car.year, car.fuel_type.value, car.mileage) == (
            "Ford", "Focus", 2020, "petrol", 45000,
        ), "UI-created car did not persist the expected fields"
        response = client.get(f"/cars/{car.id}/maintenance", headers=headers)
        response.raise_for_status()
        schedules = SCHEDULE_LIST.validate_python(response.json())
        assert {row.type for row in schedules} == {
            "mot", "road_tax", "insurance", "full_service", "oil_change",
        }, "Suggested reminders were not saved"

    login_headers = login(client, fixtures.login_email, fixtures.password)
    response = client.get(f"/cars/{fixtures.login_car.id}", headers=login_headers)
    response.raise_for_status()
    assert CarRead.model_validate(response.json()) == fixtures.login_car
    response = client.get("/auth/me", headers=login_headers)
    response.raise_for_status()
    expected_country = "GB" if api_only else "IE"
    assert UserRead.model_validate(response.json()).country == expected_country

    maintenance_headers = login(client, fixtures.maintenance_email, fixtures.password)
    response = client.get(
        f"/maintenance/{fixtures.schedule.id}/history", headers=maintenance_headers,
    )
    response.raise_for_status()
    events = EVENT_LIST.validate_python(response.json())
    if api_only:
        assert events == [], "Fixture schedule should have no completion history"
    else:
        assert len(events) == 1, "UI completion must create exactly one history event"
        assert events[0].mileage_at_completion == 45000
        assert events[0].completed_at == date.today()
        response = client.get(
            f"/cars/{fixtures.maintenance_car.id}/maintenance", headers=maintenance_headers,
        )
        response.raise_for_status()
        schedules = SCHEDULE_LIST.validate_python(response.json())
        assert len(schedules) == 1 and schedules[0].next_due_date is not None
        assert schedules[0].next_due_date > date.today()

    verify_garage_search(client, fixtures)

    assert client.get("/cars").status_code == 401
    assert client.post("/auth/login", json={
        "email": fixtures.login_email, "password": "incorrect-password",
    }).status_code == 401
    assert client.get(
        f"/cars/{fixtures.maintenance_car.id}", headers=login_headers,
    ).status_code == 404, "Other users must not be able to fetch fixture cars"
    print("Persistence, authentication, and ownership assertions passed.", flush=True)


def preflight(api_only: bool) -> None:
    commands = ["docker"] if not os.environ.get("E2E_POSTGRES_URL") else []
    if not api_only:
        commands += ["node", "npx", "pod", "java", "maestro", "xcrun", "xcodebuild"]
    for command in commands:
        if shutil.which(command) is None:
            raise RuntimeError(f"Required command {command!r} is missing from PATH")
    if not api_only:
        for version_command in (
            ["node", "--version"], ["pod", "--version"], ["maestro", "--version"],
        ):
            run(version_command)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--api-only", action="store_true",
        help="Validate disposable API/database fixtures without claiming native UI coverage",
    )
    args = parser.parse_args()
    preflight(args.api_only)
    artifacts = MOBILE_DIR / ".e2e-artifacts" / uuid4().hex
    artifacts.mkdir(parents=True)
    print(f"E2E logs and reports: {artifacts}", flush=True)
    status = "FAIL"
    native_ui_status = "SKIPPED" if args.api_only else "UNVERIFIED"
    try:
        with test_database(os.environ.get("E2E_POSTGRES_URL")) as database_url:
            env = test_environment(database_url)
            run([sys.executable, "-m", "alembic", "upgrade", "head"], env=env)
            run([sys.executable, "-m", "scripts.seed_vehicle_catalogue"], env=env)
            with (
                artifacts.joinpath("api.log").open("w") as log,
                api_server(env, log) as base_url,
                httpx.Client(base_url=base_url, timeout=30, trust_env=False) as client,
            ):
                fixtures = seed_fixtures(client)
                if not args.api_only:
                    native_ui_status = "FAIL"
                    run(["bash", str(MOBILE_DIR / "scripts/e2e-ios.sh")], env={
                        **env, **fixtures.maestro_env(),
                        "EXPO_PUBLIC_API_URL": base_url,
                        "E2E_FLOW": ".maestro/api",
                        "E2E_ARTIFACTS": str(artifacts),
                    })
                    native_ui_status = "PASS"
                verify_fixtures(client, fixtures, api_only=args.api_only)
        status = "API_ONLY_PASS" if args.api_only else "PASS"
    finally:
        artifacts.joinpath("result.json").write_text(
            json.dumps({
                "status": status,
                "native_ui_status": native_ui_status,
                "finished_at": datetime.now(UTC).isoformat(),
            }, indent=2) + "\n",
        )
        print(f"E2E result: {status}; artifacts: {artifacts}", flush=True)


def interrupted(signum: int, frame: object) -> None:
    raise KeyboardInterrupt(f"E2E interrupted by signal {signum}")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
