# CarIQ — root Makefile. Orchestrates all workspaces from one place.

.PHONY: setup dev dev-api dev-mobile lint test types types-check \
        db-up db-down db-reset db-shell migrate migrate-down migration \
        seed-catalogue

# ── Setup ─────────────────────────────────────────────────────────────────────
setup:
	@echo "=== Installing API deps ==="
	cd apps/api && uv sync
	@echo "=== Installing mobile deps ==="
	cd apps/mobile && npm install
	@echo "=== Installing shared-types deps ==="
	cd packages/shared-types && npm install
	@echo ""
	@echo "Done. Copy apps/api/.env.example → apps/api/.env and fill in values."
	@echo "Copy apps/mobile/.env.example → apps/mobile/.env.local and set EXPO_PUBLIC_API_URL."

# ── Dev servers ───────────────────────────────────────────────────────────────
dev:
	@echo "Start Postgres first (make db-up), then run dev-api and dev-mobile in separate terminals."

dev-api:
	cd apps/api && uv run uvicorn app.main:app --reload --port 8000

dev-mobile:
	cd apps/mobile && npx expo start

# ── Lint ──────────────────────────────────────────────────────────────────────
lint:
	cd apps/api && uv run ruff check . && uv run mypy app
	cd apps/mobile && npx eslint . --max-warnings 0

# ── Test ──────────────────────────────────────────────────────────────────────
test:
	cd apps/api && uv run pytest -v

# ── Type generation ───────────────────────────────────────────────────────────
types:
	cd packages/shared-types && npm run generate

# CI guard: regenerate and fail if the committed types drift from the schemas.
types-check: types
	@git diff --exit-code apps/mobile/src/types/api.ts \
		|| (echo "generated types are stale — run 'make types' and commit the result" && exit 1)

# ── Database (docker-compose Postgres + Alembic) ──────────────────────────────
db-up:
	docker compose up -d postgres

db-down:
	docker compose down

db-reset:
	docker compose down -v
	docker compose up -d postgres
	@until docker compose exec -T postgres pg_isready -U postgres -d cariq > /dev/null 2>&1; do sleep 1; done
	cd apps/api && uv run alembic upgrade head

db-shell:
	docker compose exec postgres psql -U postgres -d cariq

migrate:
	cd apps/api && uv run alembic upgrade head

migrate-down:
	cd apps/api && uv run alembic downgrade -1

# Usage: make migration MSG="add foo to bar"
migration:
	cd apps/api && uv run alembic revision --autogenerate -m "$(MSG)"

# ── Seed data ────────────────────────────────────────────────────────────────
seed-catalogue:
	cd apps/api && uv run python scripts/seed_vehicle_catalogue.py
