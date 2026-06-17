# CarIQ — root Makefile. Orchestrates all workspaces from one place.

.PHONY: setup dev dev-api dev-mobile lint test types \
        db-up db-down db-reset db-studio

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
	@echo "Start the Supabase stack first (make db-up), then run dev-api and dev-mobile in separate terminals."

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

# ── Supabase local stack ───────────────────────────────────────────────────────
db-up:
	supabase start

db-down:
	supabase stop

db-reset:
	supabase db reset

db-studio:
	@echo "Studio is at http://localhost:54323"
	@open http://localhost:54323 2>/dev/null || xdg-open http://localhost:54323 2>/dev/null || true
