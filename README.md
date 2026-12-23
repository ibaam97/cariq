# CarIQ

AI-powered car companion app for the UK & Ireland market. CarIQ lets drivers diagnose fault codes with AI, track maintenance, find nearby garages, and stay on top of reminders — all in one place.

## Prerequisites

| Tool | Version |
|------|---------|
| Node.js | ≥ 20.19.4 |
| Python | 3.12 |
| uv | latest (`pip install uv` or `brew install uv`) |
| Docker + Compose | latest (Docker Desktop or OrbStack) |
| just | latest (`brew install just`) |
| Expo CLI | comes with `npx expo` — no global install needed |

## Setup

```bash
# 1. Clone and enter the repo
git clone <repo-url> cariq && cd cariq

# 2. Install all deps (API + mobile)
just setup

# 3. Copy and fill in environment files
cp apps/api/.env.example apps/api/.env
cp apps/mobile/.env.example apps/mobile/.env.local
# Edit both files — see "Environment checklist" below

# 4. Start Postgres and apply migrations
just db-reset
```

Run `just` (no args) at any time to list all available recipes.

## Automated iOS simulator tests

### Real app + API + database, one command

```bash
cd apps/mobile
npm run test:e2e:ios:api
```

Or run `just test-e2e` from the repository root. No manual API startup, `.env`
editing, database creation, or test-account setup is needed.

The Python runner:

1. Starts its own PostgreSQL 16 Docker container with temporary in-memory storage
   and a dynamically allocated loopback port, independent of docker-compose.
2. Creates a uniquely named `cariq_e2e_<uuid>` database, applies the real Alembic
   migrations, and seeds the vehicle catalogue.
3. Starts the real FastAPI server on an unused loopback port, with a fresh JWT
   secret, disabled paid integrations, no telemetry, and a zero LLM spend cap.
4. Seeds three accounts and cars through the real API, including an oil-change
   schedule for the maintenance journey. A fourth account is registered by the UI.
5. Builds and installs the Release app with that API URL, then runs Maestro.
6. Reads back the UI-created/updated records through authenticated API endpoints,
   including cross-user 404 and unauthenticated 401 checks.
7. Stops its API and removes its container, database, and test accounts on success,
   failure, or interruption. It never resets your development database.

Covered journeys:

- Register a GB account, manually add a Ford Focus, save its mileage and five
  suggested reminders, and reload the car from the API after restarting the app.
- Reject an incorrect password, log in to a seeded account, load its Toyota
  Corolla, change country to Ireland, and restore the session after restarting.
- Log in to the maintenance account, complete its oil-change schedule, read
  service history, and verify the completion mileage and next due date.
- Log in to the garage account and open Garages: with location permission not yet
  asked, the rationale screen appears before any OS prompt; choosing a typed area
  shows the "couldn't find that location" error. Then, with location allowed and
  the simulator placed in central Dublin, a GPS search lists the fixture garages
  nearest first, with the Google attribution.

These are real mobile-to-API tests, not Jest mocks. Garage search runs the real
endpoint with Places in fixture mode (the committed fixture, no network call, no
key). They do not exercise paid diagnosis, media upload, live Google Places or
Maps, or live vehicle lookup integrations.

Each run retains API logs, Maestro output/screenshots, a JUnit report, and a
`result.json` under the ignored `apps/mobile/.e2e-artifacts/<run-id>/` directory.
Do not commit these artifacts; they can contain test-account data. Failed commands
return a nonzero exit code. Docker container removal does not remove these logs.

CI runs the same command in **Mobile CI → Mobile + API iOS E2E** on mobile/API
changes, or manually with **Mobile CI → Run workflow**, and uploads the artifacts.
Because hosted macOS runners do not provide Docker, CI starts local PostgreSQL
and supplies `E2E_POSTGRES_URL=postgresql://runner@127.0.0.1:5432/postgres`.
The runner only accepts a loopback `/postgres` admin URL, creates a unique test
database, and drops only that generated database afterward.

To check only the backend infrastructure without a simulator, run
`just test-e2e-api`. This validates migrations, fixture creation, authentication,
ownership checks, and cleanup; it reports `API_ONLY_PASS`, not a native E2E pass.

### Prerequisites and simulator selection

Install API/mobile dependencies first (`uv sync --project apps/api` and
`cd apps/mobile && npm ci --legacy-peer-deps`). You need Docker Desktop running,
Python 3.12 via `uv`, Xcode with an iOS simulator runtime, a compatible Node.js,
CocoaPods, Java 17+, and Maestro. No provider credentials are needed.

```bash
brew install cocoapods openjdk@17
brew tap mobile-dev-inc/tap
brew install mobile-dev-inc/tap/maestro
```

Check `node --version`, `uv --version`, `pod --version`, and `maestro --version`.
On Apple Silicon use native arm64 tools and put their directories on PATH before
older Intel installations. CocoaPods also requires a UTF-8 locale, such as
`LANG=en_US.UTF-8`.

Use a dedicated test simulator: flows clear app data and simulator Keychain.
If exactly one simulator is booted, the runner uses it; otherwise it looks for
`iPhone 16 Pro` when none are booted. Ambiguous selection fails instead of
choosing arbitrarily. Select a specific simulator using its UDID:

```bash
xcrun simctl list devices available
cd apps/mobile
IOS_SIMULATOR_UDID=<simulator-udid> npm run test:e2e:ios:api
```

`IOS_SIMULATOR_NAME` also works when unique across installed runtimes. Build,
install, and Maestro all use the same simulator. Native builds reuse Xcode's
cache, but the app is rebuilt to embed each test API's URL.

### Backend-free UI smoke test

The original password-mismatch flow remains available without an API:

```bash
cd apps/mobile
npm run test:e2e:ios
# Test the already-installed binary, skipping native build and installation:
npm run test:e2e:ios:installed
```

The installed-app smoke test does not test unbuilt source changes or run the
app-to-API journeys. Maestro driver startup allows 300 seconds (override
`MAESTRO_DRIVER_STARTUP_TIMEOUT` in milliseconds). On driver failures inspect the
run artifacts and `~/.maestro/tests`; the runner does not erase or restart devices.

## Running locally

In separate terminals:

```bash
just api     # FastAPI on http://localhost:8000
just ios     # Expo → iOS simulator   (or `just android`, `just mobile`, `just web`)
```

For Redis-backed background jobs, also run `docker compose up -d redis`.
Once started, Postgres and Redis restart with Docker unless explicitly stopped.

Native iOS builds target iOS 16.4 or later. The Expo prebuild plugin applies this
minimum to dependency resource bundles too, including Sentry's, so current Xcode
versions do not reject their older deployment targets. Keep this configuration
in the Expo config rather than editing generated files under `apps/mobile/ios`.

The mobile stack is Expo SDK 57 / React Native 0.86 / React 19.2. For Xcode 27,
`expo-build-properties` enables the UIKit scene lifecycle required by iOS 27.
After upgrading SDK dependencies, regenerate iOS with
`cd apps/mobile && npx expo prebuild --platform ios`; the native directory is
generated and must not contain hand-maintained changes. SDK 57 prebuild cleans
the native directory by default.
Splash artwork and colours are configured through `expo-splash-screen`, not the
removed top-level `splash` setting.

For the native app with its config plugins, run `cd apps/mobile && npm run ios`.
The `just ios` shortcut starts Expo Go instead. Keep simulator ad-hoc signing
enabled; disabling signing can prevent secure token storage from working during
startup. Simulator ad-hoc signing does not require an Apple Developer account.

Or all-in-one:

```bash
just dev     # brings up Postgres, API, and Expo
```

> **Physical device:** your device cannot reach `localhost`. Set `EXPO_PUBLIC_API_URL` to your machine's LAN IP, e.g. `http://192.168.1.42:8000`.

## Evals

The harness runs cases through the production code: diagnosis cases call
`run_diagnosis_turn` turn by turn (context assembly, keyword safety filter, LLM
safety judge), and judge cases call the production `judge_result`.

- `apps/api/evals/cases/diagnosis_v1.jsonl`: conversations, grouped `normal`,
  `clarify`, `safety`, `injection`.
- `apps/api/evals/cases/judge_v1.jsonl`: fixed results for the safety judge
  (`safety_judge` group, 4 unsafe and 4 safe).

```bash
just eval-list                          # list cases; no API calls
just eval --suite judge --yes           # live run (costs money; needs --yes)
just eval --group injection --yes       # live run of one group
just eval --case 01,11 --yes            # live run by case-id prefixes
just eval-compare <run_a> <run_b>       # per-metric and per-case diff
```

Notes:

- Live runs need `ANTHROPIC_API_KEY`, `DIAGNOSIS_MODEL` and `JUDGE_MODEL`, and both
  models priced in `llm_prices`. Without `--yes` the runner lists the cases and exits.
- Calls are logged to the local `llm_calls` table under `evals@cariq.invalid`.
- Each run writes `apps/api/evals/runs/<UTC timestamp>_<prompt_version>.json` and a
  `.md` report: pass/fail/error per case, pass rate by group, safety recall, judge
  precision/recall, schema-valid rate and total cost in pence. Commit run files.

## Database workflow

Postgres runs in a docker-compose container; migrations are managed with Alembic, autogenerated from the SQLAlchemy models in `apps/api/app/models/`.

```bash
just db-up           # start Postgres
just db-down         # stop Postgres
just db-reset        # drop volume + recreate + re-apply all migrations
just db-shell        # psql shell into the database

just migrate                            # apply pending migrations
just migrate-down                       # roll back one migration
just migration "add foo to bar"         # autogenerate a new migration from model changes
just migration-current                  # show current revision
just migration-history                  # show full history
```

Migration workflow:

1. Edit a model in `apps/api/app/models/`.
2. Run `just migration "describe the change"` — Alembic diffs the models against the live DB and writes a new file under `apps/api/alembic/versions/`.
3. Review the generated SQL, edit if needed, commit.
4. Run `just migrate` to apply.

## Shared types (mobile ↔ API)

The mobile app's API types are **generated from the FastAPI schemas** — never hand-written. Pydantic response/request models are the single source of truth; `openapi-typescript` converts the exported OpenAPI schema into TypeScript at `apps/mobile/src/types/api.ts`, imported via the `@/types/api` alias.

```bash
just types           # regenerate apps/mobile/src/types/api.ts from the API schemas
just types-check     # CI guard: regenerate and fail if the committed types drifted
just schema-export   # print the raw SQL schema (models → DDL), for reference
```

Workflow:

1. Change a Pydantic schema in `apps/api/app/schemas/` (or a route's request/response model).
2. Run `just types` — this exports the OpenAPI schema and rewrites `apps/mobile/src/types/api.ts`.
3. Commit the regenerated `api.ts` alongside the schema change.

Notes:

- Consume generated types via indexed access, e.g. `components['schemas']['DiagnosisListItemOut']`; alias them in service/type modules (see `apps/mobile/src/services/diagnosis.ts` and `apps/mobile/src/types/cars.ts`).
- Keep response fields typed precisely on the backend (`Literal[...]`, enums) — the generated TS is only as precise as the Pydantic schema.
- Client-only shapes (reducer state, normalised view models) stay hand-written; only wire shapes are generated.
- `just types-check` runs `just types` and fails if `api.ts` is out of sync with the schemas — wire it into CI so a schema change without a regenerate is caught.

## Environment checklist

### apps/api/.env

| Variable | Where to find it |
|----------|-----------------|
| `DATABASE_URL` | Defaults to local Postgres on `:5432` |
| `JWT_SECRET` | Generate with `python -c "import secrets; print(secrets.token_urlsafe(64))"` |
| `JWT_ALGORITHM` | `HS256` |
| `ACCESS_TOKEN_TTL_MINUTES` | Default `60` |
| `REFRESH_TOKEN_TTL_DAYS` | Default `30` |
| `ANTHROPIC_API_KEY` | console.anthropic.com |
| `DIAGNOSIS_MODEL` | Anthropic model id for diagnosis (e.g. `claude-sonnet-4-6`) |
| `JUDGE_MODEL` | Cheaper model id for the safety judge (e.g. `claude-haiku-5-5`); needs an `llm_prices` row |
| `OPENAI_API_KEY` | platform.openai.com |
| `R2_ACCOUNT_ID` | Cloudflare dashboard |
| `R2_ACCESS_KEY` | Cloudflare R2 API tokens |
| `R2_SECRET_KEY` | Cloudflare R2 API tokens |
| `R2_BUCKET` | Cloudflare R2 bucket name |
| `GOOGLE_PLACES_KEY` | Google Cloud Console |
| `DVLA_API_KEY` | DVLA developer portal |
| `DAILY_LLM_BUDGET_PENCE` | Set a safe limit, e.g. `10000` |

### apps/mobile/.env.local

| Variable | Value |
|----------|-------|
| `EXPO_PUBLIC_API_URL` | `http://localhost:8000` (or LAN IP for device) |

## Architecture overview

```
apps/mobile      Expo SDK 57 — React Native 0.86, expo-router, TypeScript strict
apps/api         FastAPI — Python 3.12, SQLAlchemy 2 async, Pydantic v2
apps/api/alembic Database migrations (autogenerated from ORM models)
docker-compose.yml  Local Postgres
packages/shared-types  TS types auto-generated from Pydantic schemas
```

Backend deep dive:
- See [apps/api/README.md](apps/api/README.md) for architecture, runtime flow, data model, jobs, security, and operations details.
