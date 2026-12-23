# CarIQ — root justfile. Orchestrates all workspaces from one place.
# Run `just` to see available recipes.

set shell := ["bash", "-cu"]

api_dir    := "apps/api"
mobile_dir := "apps/mobile"
types_dir  := "packages/shared-types"

# Default: list recipes
default:
    @just --list

# ── Setup ─────────────────────────────────────────────────────────────────────
setup:
    @echo "=== Installing API deps ==="
    cd {{api_dir}} && uv sync
    @echo "=== Installing mobile deps ==="
    cd {{mobile_dir}} && npm install
    @echo "=== Installing shared-types deps ==="
    cd {{types_dir}} && npm install
    @echo ""
    @echo "Done. Copy apps/api/.env.example → apps/api/.env and fill in values."
    @echo "Copy apps/mobile/.env.example → apps/mobile/.env.local and set EXPO_PUBLIC_API_URL."

# ── Dev servers ───────────────────────────────────────────────────────────────
# One-shot local dev: Postgres + API + Expo (iOS by default).
# Output is interleaved in this terminal. Ctrl+C stops API + Expo; Postgres
# keeps running in the background — stop it with `just db-down`.
# Override the mobile target with `platform=android just dev` or `platform=mobile just dev`.
platform := "ios"

dev:
    @echo "→ starting Postgres (no-op if already up)…"
    for port in 8000 8081 8082; do \
        pids=$(lsof -ti:$port 2>/dev/null || true); \
        if [ -n "$pids" ]; then kill -9 $pids 2>/dev/null || true; fi; \
    done
    docker compose up -d postgres
    @echo "→ launching API on :8000 and Expo ({{platform}})…  Ctrl+C to stop both."
    set -m; trap 'kill 0' EXIT INT TERM; \
        (cd {{api_dir}} && uv run uvicorn app.main:app --reload --port 8000) & \
        (cd {{mobile_dir}} && npx expo start --{{platform}} --localhost) & \
        wait

# Stop everything started by `just dev` (Postgres container).
dev-stop:
    docker compose down

# Backend (FastAPI)
api:
    cd {{api_dir}} && uv run uvicorn app.main:app --reload --port 8000

# Mobile — Expo DevTools (pick platform interactively)
mobile:
    cd {{mobile_dir}} && npx expo start

# Mobile — launch directly into iOS simulator
ios:
    cd {{mobile_dir}} && npx expo start --ios

# Mobile — launch directly into Android emulator
android:
    cd {{mobile_dir}} && npx expo start --android

# Mobile — web target
web:
    cd {{mobile_dir}} && npx expo start --web

# ── Lint / typecheck / test ───────────────────────────────────────────────────
lint:
    cd {{api_dir}} && uv run ruff check . && uv run mypy app
    cd {{mobile_dir}} && npx eslint . --max-warnings 0

lint-api:
    cd {{api_dir}} && uv run ruff check . && uv run mypy app

lint-mobile:
    cd {{mobile_dir}} && npx eslint . --max-warnings 0

typecheck:
    cd {{mobile_dir}} && npm run typecheck

test:
    cd {{api_dir}} && uv run pytest -v

# Pass-through args, e.g. `just test-api -k health`
test-api *args:
    cd {{api_dir}} && uv run pytest -v {{args}}

# Real native app + disposable PostgreSQL + FastAPI, with automatic cleanup.
test-e2e:
    cd {{api_dir}} && uv run python -m scripts.e2e_ios

# Validate test infrastructure without claiming simulator UI coverage.
test-e2e-api:
    cd {{api_dir}} && uv run python -m scripts.e2e_ios --api-only

# ── Evals ───────────────────────────────────────────────────────────────────
# Eval run through the production pipeline and judge. Live runs cost money and
# need --yes, e.g. `just eval --suite judge --yes` or `just eval --case 01,11 --yes`.
eval *args:
    cd {{api_dir}} && uv run python -m evals.run {{args}}

# List the eval cases without calling any model.
eval-list *args:
    cd {{api_dir}} && uv run python -m evals.run --list {{args}}

# Per-metric and per-case diff of two runs (path or run id in evals/runs).
eval-compare run_a run_b:
    cd {{api_dir}} && uv run python -m evals.compare {{run_a}} {{run_b}}

# ── Shared types ──────────────────────────────────────────────────────────────
# Regenerate apps/mobile/src/types/api.ts from the FastAPI OpenAPI schema.
types:
    cd {{types_dir}} && npm run generate

# CI guard: regenerate and fail if the committed types drift from the schemas.
types-check: types
    git diff --exit-code {{mobile_dir}}/src/types/api.ts \
        || (echo "generated types are stale — run 'just types' and commit the result" && exit 1)

schema-export:
    cd {{api_dir}} && uv run python scripts/export_schema.py

# ── Database (docker-compose Postgres + Alembic) ──────────────────────────────
db-up:
    docker compose up -d postgres

db-down:
    docker compose down

# Drop + recreate the database, then re-apply all migrations from scratch.
db-reset:
    docker compose down -v
    docker compose up -d postgres
    @echo "→ waiting for Postgres to be ready…"
    until docker compose exec -T postgres pg_isready -U postgres -d cariq > /dev/null 2>&1; do sleep 1; done
    cd {{api_dir}} && uv run alembic upgrade head

db-status:
    docker compose ps

db-shell:
    docker compose exec postgres psql -U postgres -d cariq

# ── Alembic migrations ────────────────────────────────────────────────────────
# Apply all pending migrations.
migrate:
    cd {{api_dir}} && uv run alembic upgrade head

# Roll back one migration.
migrate-down:
    cd {{api_dir}} && uv run alembic downgrade -1

# Autogenerate a new migration from current ORM models vs live DB.
# Usage: `just migration "add foo to bar"`
migration message:
    cd {{api_dir}} && uv run alembic revision --autogenerate -m "{{message}}"

# Show current revision in the DB.
migration-current:
    cd {{api_dir}} && uv run alembic current

# Show full migration history.
migration-history:
    cd {{api_dir}} && uv run alembic history

# ── Seed data ────────────────────────────────────────────────────────────────
# Idempotent seed of the vehicle_catalogue table from seed_data/vehicle_catalogue.json.
seed-catalogue:
    cd {{api_dir}} && uv run python scripts/seed_vehicle_catalogue.py
