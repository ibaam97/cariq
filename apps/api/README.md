# CarIQ Backend

This document is a deep technical guide to the CarIQ backend in `apps/api`.

If you want a learner-first walkthrough, start with `README.learning.md`.

It covers:
- architecture and design principles
- frameworks and libraries
- module layout and responsibilities
- request/job/data flows
- security and ownership model
- migrations, testing, observability, and operations
- extension patterns for new features

## 1) What This Backend Is

CarIQ backend is an async Python API for:
- user auth (email/password + JWT)
- user-owned cars and maintenance schedules
- AI-assisted diagnosis conversations
- reminder feed generation and read-state management
- observability and cost tracking for AI/external calls

Core goals reflected in implementation:
- strong ownership boundaries for all user-owned data
- schema-first API contracts through Pydantic
- model-driven database migrations through SQLAlchemy + Alembic
- explicit async boundaries for API requests and background jobs
- safe, observable LLM integration with spend controls

## 2) Tech Stack

## Language and Runtime
- Python 3.12
- ASGI runtime via Uvicorn

## API and Validation
- FastAPI for routing, dependency injection, OpenAPI generation
- Pydantic v2 for request/response schemas

## Persistence
- PostgreSQL 16 (local via Docker Compose)
- SQLAlchemy 2.0 async ORM, installed with the `asyncio` extra so `greenlet` is
  available on all supported architectures, including Apple Silicon
- asyncpg driver
- Alembic for schema migrations

## Jobs and Scheduling
- arq for Redis-backed background jobs
- Redis 7 for queue + cron scheduling backend

## AI and External Integrations
- Anthropic SDK for diagnosis model calls
- OpenAI SDK present as dependency (future/parallel provider support)
- boto3 for Cloudflare R2 integrations
- httpx for external HTTP calls

## Observability and Reliability
- Sentry for error tracking and alerting
- Logfire instrumentation (FastAPI, SQLAlchemy, HTTPX, Anthropic)
- Structured persistence of LLM call metrics in `llm_calls`
- Structured persistence of external API calls in `external_api_calls`

## Tooling and Quality
- `uv` for dependency and virtual environment management
- pytest + pytest-asyncio for tests
- Ruff for linting/imports
- mypy strict mode for static typing

### Type checking
Run a one-off check from the API project root:

```bash
cd /Users/ibrahimayodeji/cariq/apps/api
uv run mypy .
```

Run a live watcher while editing Python files:

```bash
cd /Users/ibrahimayodeji/cariq
uv run python apps/api/scripts/watch_mypy.py
```

The watcher starts by running mypy immediately, then watches [apps/api](apps/api) for Python changes and re-runs mypy automatically until you stop it with `Ctrl+C`.

Source: `pyproject.toml`, `app/core/*`, `app/worker.py`.

## 3) High-Level Architecture

```mermaid
flowchart LR
  Mobile[Expo Mobile App] -->|HTTPS + JWT| API[FastAPI app.main]
  API --> Routers[Routers]
  Routers --> Services[Service Layer]
  Services --> DB[(PostgreSQL)]
  Services --> LLM[Anthropic Model API]
  Services --> External[DVLA / Google / R2]

  API --> Obs[(Sentry + Logfire)]
  Services --> Metrics[(llm_calls / external_api_calls)]

  Worker[arq Worker] -->|cron scan| Jobs[Jobs: reminders]
  Jobs --> DB
  Jobs --> Redis[(Redis)]
  Jobs --> Obs
```

Key architectural split:
- HTTP request path: router -> service -> DB/API integrations -> schema response
- async job path: arq worker -> job function -> service helpers -> DB

## 4) Project Structure

## Entry and configuration
- `app/main.py`: FastAPI app setup, middleware, router registration, startup validations, health endpoint
- `app/core/config.py`: environment-backed settings
- `app/core/security.py`: password hashing + JWT issue/verify
- `app/core/observability.py`: Sentry + Logfire initialization and scrubbing

## API layer
- `app/routers/`: endpoint modules by domain (`auth`, `cars`, `diagnoses`, `maintenance`, `reminders`, etc.)
- `app/api/deps.py`: shared dependencies (`get_current_user`, ownership guards)

## Domain/service layer
- `app/services/`: business logic, data access patterns, and external integration orchestration
- notable domains:
  - `services/auth.py`
  - `services/cars.py`
  - `services/diagnosis/*`
  - `services/maintenance/*`

## Data layer
- `app/models/`: SQLAlchemy ORM models (source of truth for schema)
- `app/db/session.py`: async engine/session factory and FastAPI session dependency
- `alembic/`: migration environment and revision history

## Background execution
- `app/worker.py`: arq worker settings, cron schedule, startup/shutdown hooks
- `app/jobs/reminders.py`: scan-and-fan-out reminders workflow
- `app/jobs/health.py`: DB connectivity job health check

## Contracts and schemas
- `app/schemas/`: request/response models for all API domains

## Quality
- `tests/`: API, service, and jobs test coverage

## 5) Design Principles in This Codebase

## 5.1 Ownership is enforced in app logic
There is no DB-level RLS in local architecture. Ownership is enforced by service-layer query scoping and dependency guards.

Patterns used:
- every user-owned lookup includes `user_id` in the same SQL query
- router dependencies like `get_car_or_404` and `get_diagnosis_or_404` gate access
- missing and not-owned collapse to 404 to avoid existence leakage

References:
- `app/api/deps.py`
- `app/services/cars.py`
- `app/services/maintenance/store.py`

## 5.2 Service layer is the business logic boundary
Routers stay thin:
- parse input
- call service functions
- map domain exceptions to HTTP status codes

This keeps domain logic testable without HTTP transport.

## 5.3 Model-driven schema lifecycle
ORM models in `app/models/` define schema intent. Alembic autogenerate diffs this model graph against DB and produces revision scripts.

## 5.4 Async everywhere for I/O
- async DB sessions and queries
- async HTTP/SDK calls
- async job handlers

## 5.5 Best-effort observability
Telemetry should not take down features:
- LLM call write path catches/rolls back errors and continues
- Logfire initialization is wrapped to avoid startup hard-fail

## 6) Request Lifecycle

```mermaid
sequenceDiagram
  participant C as Client
  participant R as FastAPI Router
  participant D as Dependency
  participant S as Service
  participant P as PostgreSQL

  C->>R: HTTP request + Bearer token
  R->>D: get_current_user()
  D-->>R: user_id
  R->>S: domain operation(user_id, payload)
  S->>P: async SQL (scoped by user_id)
  P-->>S: rows
  S-->>R: domain object/result
  R-->>C: Pydantic response
```

Important implementation details:
- `get_db` yields one `AsyncSession` per request scope
- authentication uses HS256 JWT with explicit token type checks (`access` vs `refresh`)
- schemas are always response-modeled through Pydantic models

## 7) Core Domains

## 7.1 Auth Domain
Files:
- `app/routers/auth.py`
- `app/services/auth.py`
- `app/core/security.py`

Capabilities:
- signup/login
- refresh token exchange
- `/auth/me` read/update profile country

Security model:
- bcrypt password hashes only
- token payload includes `sub`, `type`, `iat`, `exp`
- `decode_token(..., expected_type=...)` prevents token-type confusion

## 7.2 Cars Domain
Files:
- `app/routers/cars.py`
- `app/services/cars.py`
- `app/models/cars.py`

Capabilities:
- CRUD for user-owned cars
- car-scoped maintenance list/create endpoints

Model-level guards:
- check constraints on year, mileage, fuel/transmission/drivetrain enums

## 7.3 Diagnosis Domain
Files:
- `app/routers/diagnoses.py`
- `app/services/diagnosis/pipeline.py`
- `app/services/diagnosis/store.py`
- `app/services/diagnosis/claude_client.py`
- `app/services/diagnosis/judge.py`
- `app/services/diagnosis/prompt_loader.py`
- `app/services/diagnosis/quota.py`

Flow summary:
1. Create diagnosis with server-built context snapshot (`car_context`, `user_context`).
2. Stream each turn via SSE endpoint (`/diagnosis/{id}/turn`).
3. Persist user message before model call.
4. Call model, enforce budget logic, then on a completed result run the keyword safety
   filter and the LLM safety judge (`JUDGE_MODEL`, `prompts/safety_judge_v1.md`), then
   persist the assistant outcome with the judge outcome on `diagnosis_results`.
   A judge that is unavailable fails closed on safety-related results.
5. Emit typed SSE event(s) to client.

Key controls:
- monthly quota reservation (`usage_counters` via upsert)
- global daily spend cap check before turn execution (diagnosis + safety judge spend)
- prompt hash/version snapshot per diagnosis
- persisted result record for completed diagnosis

## 7.4 Maintenance Domain
Files:
- `app/routers/maintenance.py`
- `app/services/maintenance/store.py`
- `app/services/maintenance/projection.py`
- `app/services/maintenance/presets.py`

Capabilities:
- presets by country
- create/list/update/delete schedules
- complete schedule with roll-forward projection
- schedule history

Projection model:
- supports month and/or mileage intervals
- supports roll policies (`from_completion`, `from_due_date`, `custom`)
- custom strategy registry with fail-safe fallback + Sentry alarm on unknown strategy

## 7.5 Reminders Domain
Files:
- `app/routers/reminders.py`
- `app/services/maintenance/feed.py`
- `app/services/maintenance/notifications.py`
- `app/models/reminder_notification.py`

Capabilities:
- reminders feed (`unread_count`, item list)
- mark single reminder read
- mark all read

Design note:
- `ReminderNotification` denormalizes `user_id` for feed-read efficiency

## 8) Background Jobs: Scan-and-Fan-Out

Files:
- `app/worker.py`
- `app/jobs/reminders.py`
- `app/jobs/health.py`

Job strategy:
- cron at 08:00 UTC runs `scan_due_reminders`
- scan finds due pending schedules
- each schedule is enqueued as its own `notify_reminder` job

Why this design:
- per-schedule retries and isolation
- avoids partial-loop failure ambiguity in one giant batch job

Idempotency and correctness:
- `notify_reminder` checks `should_notify` throttle guard
- notification insert and `last_notified_at` update happen in one transaction
- rollback on failure prevents divergence
- at-least-once delivery is safe

```mermaid
flowchart TD
  A[Cron scan_due_reminders] --> B[Query due schedules]
  B --> C[enqueue notify_reminder per schedule]
  C --> D[notify_reminder job]
  D --> E{should_notify?}
  E -- no --> F[skip]
  E -- yes --> G[insert reminder_notification]
  G --> H[set schedule.last_notified_at]
  H --> I[commit transaction]
```

## 9) Data Model Overview

Primary entities:
- users
- cars
- diagnoses
- messages
- diagnosis_results
- usage_counters
- maintenance_schedules
- maintenance_events
- reminder_notifications
- llm_calls
- external_api_calls
- vehicle_catalogue (+ lookups)

Common design patterns:
- UUID primary keys
- timezone-aware timestamps
- explicit indexes for user/lookup/feed paths
- check constraints for enum-like string columns
- cascade delete from user to owned data

Model registry:
- `app/models/__init__.py` ensures Alembic metadata completeness

## 10) Observability and Cost Controls

## Sentry
- initialized in both API and worker
- environment and release tags (`ENVIRONMENT`, `GIT_SHA`)
- request scrubbing and `send_default_pii=False`

## Logfire
- optional token-based enablement
- instruments FastAPI, Pydantic, HTTPX, SQLAlchemy, Anthropic
- scrubbing callback protects sensitive payloads

## LLM call ledger
- every diagnosis model call records:
  - provider, model
  - prompt version/hash
  - token in/out
  - cost pence
  - latency
  - status/error type

## Spend gating
- endpoint guard denies model turns when daily cap reached
- quota guard blocks free-tier users over monthly limit

## 11) Configuration and Environments

Settings source:
- `app/core/config.py` (`pydantic-settings`)
- `.env` file in `apps/api`

Critical variables:
- `DATABASE_URL`
- `REDIS_URL`
- JWT settings (`JWT_SECRET`, `JWT_ALGORITHM`, TTLs)
- AI keys/model ids (`ANTHROPIC_API_KEY`, `DIAGNOSIS_MODEL`, `JUDGE_MODEL`, `OPENAI_API_KEY`)
- external keys (R2, Google Places, DVLA)
- `DAILY_LLM_BUDGET_PENCE`
- `CORS_ORIGINS`
- observability (`SENTRY_DSN`, `LOGFIRE_TOKEN`, `CAPTURE_BODIES`)

Template:
- `.env.example`

## 12) Local Development and Operations

From repository root:

```bash
just db-up
just api
```

Run tests:

```bash
just test-api
```

Run migrations:

```bash
just migrate
just migration "describe change"
```

Run arq worker:

Option A (from API directory):

```bash
cd apps/api
uv run python -m arq app.worker.WorkerSettings
```

Option B (from repo root):

```bash
uv run --project apps/api python -m arq app.worker.WorkerSettings
```

If importing `app.*` fails from root, use:

```bash
PYTHONPATH=apps/api uv run --project apps/api python -m arq app.worker.WorkerSettings
```

Infrastructure in `docker-compose.yml`:
- Postgres: `localhost:5432`
- Redis: `localhost:6379`

## 13) Testing Strategy

Testing stack:
- pytest + pytest-asyncio
- ASGI integration tests with `httpx.AsyncClient` + `ASGITransport`

Coverage layers present in `tests/`:
- API endpoint behavior (`tests/api/*`)
- service logic (`tests/services/*`)
- worker wiring and reminder jobs (`tests/jobs/*`)
- startup validation guards (`tests/test_startup_validations.py`)

Notable reliability tests:
- reminder idempotency under repeated delivery
- transaction rollback on partial failure
- cron wiring and worker startup context

## 14) API Contract and Mobile Type Generation

FastAPI OpenAPI schema is consumed by shared type generation pipeline.

Flow:
1. backend schema changes in `app/schemas/*` and routers
2. regenerate OpenAPI-derived TypeScript from root with:

```bash
just types
```

Output consumed by mobile:
- `apps/mobile/src/types/api.ts`

This keeps wire contracts synchronized across backend and mobile.

## 15) Security Posture

Implemented controls:
- bcrypt password hashing
- JWT expiry + token type claims enforcement
- ownership-scoped queries
- 404 for not-owned resources to prevent leakage
- observability scrubbing for sensitive keys/headers

Operational expectations from architecture:
- all user-owned table access must include `user_id` scope
- service layer should be the only ORM boundary for user-owned entities
- routers should not duplicate ownership SQL queries already encoded in dependencies/services

## 16) Known Stubs and Planned Domains

Current routers include placeholders:
- `app/routers/chat.py`
- `app/routers/garages.py`

These are intentionally scaffolded for future feature branches.

## 17) How to Extend This Backend Safely

When adding a feature:
1. Define/extend Pydantic schema in `app/schemas/`.
2. Add/extend service function in `app/services/` with ownership-safe queries.
3. Expose endpoint in appropriate `app/routers/` module.
4. Add or update ORM model if needed in `app/models/`.
5. Generate migration (`just migration "..."`) and review SQL.
6. Add tests at service and API layers.
7. Regenerate shared types (`just types`) if contract changed.
8. Add observability where useful without making feature success depend on telemetry writes.

Checklist for user-owned tables:
- include `user_id` in same query as resource id
- return 404 for missing or not-owned
- avoid leaking resource existence through error distinction

## 18) Quick File Map

- app entry: `app/main.py`
- settings: `app/core/config.py`
- auth primitives: `app/core/security.py`
- request deps: `app/api/deps.py`
- DB session: `app/db/session.py`
- models registry: `app/models/__init__.py`
- migrations env: `alembic/env.py`
- worker setup: `app/worker.py`
- reminder jobs: `app/jobs/reminders.py`
- diagnosis orchestration: `app/services/diagnosis/pipeline.py`
- maintenance store/projection: `app/services/maintenance/store.py`, `app/services/maintenance/projection.py`
- reminders feed: `app/services/maintenance/feed.py`
- tests root: `tests/`

## 19) Summary

CarIQ backend is an async, service-oriented FastAPI system with:
- clear domain separation
- strong app-layer ownership guards
- model-driven schema evolution
- resilient background reminder processing
- safety- and cost-aware diagnosis orchestration
- contract-driven integration with the mobile app

For contributor workflow, follow root commands in `justfile` and keep this backend README aligned with major architectural changes.
