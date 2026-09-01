# CarIQ Backend Learning Guide

This is a learning-first companion to the main backend reference.

Use this when you are still building intuition for backend engineering and want to understand not just what this code does, but why it is structured this way.

Related docs:
- technical reference: `README.md`
- project root overview: `../README.md`

## How to Read This Guide

This guide moves in layers:
1. Backend fundamentals in plain language
2. How those fundamentals appear in this codebase
3. Real request and job flows
4. Data model, reliability, security, and scaling concepts
5. How to add features safely

You can read top to bottom, or jump to the sections you need.

## 1) Big Picture: What Is a Backend?

At a high level, a backend is a long-running program that:
- receives requests from clients (mobile/web)
- verifies identity and permissions
- executes business logic
- reads/writes persistent data
- returns a response

In CarIQ, the client is the mobile app. The backend does the trusted work:
- authentication
- ownership checks
- maintenance logic
- AI diagnosis orchestration
- observability, quota, and spend controls

## 2) What CarIQ Backend Is Built With

## Framework Core
- FastAPI: HTTP framework and dependency injection
- Pydantic v2: strict request/response validation
- SQLAlchemy async: ORM + query builder
- PostgreSQL: relational database
- Alembic: migration system
- arq + Redis: background jobs and cron-like scheduling

## Why this stack is a strong fit
- FastAPI gives typed contracts and clean dependency composition.
- Pydantic keeps wire data explicit and validated.
- SQLAlchemy async keeps DB operations structured and testable.
- PostgreSQL gives consistency and rich indexing/constraints.
- arq provides simple async job execution with retries.

## 3) Architecture in One Diagram

```mermaid
flowchart LR
  Mobile[Mobile App] -->|HTTPS| FastAPI[FastAPI Router Layer]
  FastAPI --> Deps[Dependencies: auth/db/ownership]
  FastAPI --> Services[Service Layer]
  Services --> DB[(PostgreSQL)]
  Services --> AI[Anthropic Diagnosis API]
  Services --> Ext[Other external services]
  Services --> ObsRows[(llm_calls / external_api_calls)]

  Worker[arq Worker] --> Scan[scan_due_reminders cron]
  Scan --> Fanout[enqueue notify_reminder jobs]
  Fanout --> Notify[notify_reminder]
  Notify --> DB

  FastAPI --> Sentry[(Sentry)]
  FastAPI --> Logfire[(Logfire)]
  Worker --> Sentry
  Worker --> Logfire
```

## 4) Backend Layering in This Repository

Read the backend from outside to inside:

- `app/main.py`
  - app creation and middleware
  - router registration
  - startup checks

- `app/routers/*`
  - HTTP endpoints
  - request parsing and response shaping
  - exception to status-code mapping

- `app/api/deps.py`
  - reusable dependencies (auth, ownership guards)

- `app/services/*`
  - business rules and orchestration
  - most domain logic lives here

- `app/models/*`
  - database schema as ORM definitions

- `app/schemas/*`
  - API contracts (input/output)

- `app/jobs/*` + `app/worker.py`
  - background and scheduled workflows

Mental model:
- routers are thin controllers
- services are the business brain
- models are persistence shape
- schemas are API shape

## 5) First Core Concept: Request Lifecycle

When the mobile app calls an endpoint:

1. FastAPI matches route and validates input using Pydantic.
2. Dependencies execute (e.g., decode JWT, open DB session).
3. Router calls a service function.
4. Service reads/writes DB or external APIs.
5. Service returns domain result.
6. Router serializes to response model.
7. Response returns to client.

```mermaid
sequenceDiagram
  participant Client
  participant Router
  participant Dep as Dependency
  participant Service
  participant DB

  Client->>Router: HTTP request
  Router->>Dep: get_current_user + get_db
  Dep-->>Router: user_id + AsyncSession
  Router->>Service: business operation
  Service->>DB: query/update
  DB-->>Service: result
  Service-->>Router: domain object
  Router-->>Client: validated JSON response
```

## 6) Dependency Injection: Why It Matters

FastAPI dependencies let you centralize cross-cutting logic.

In this codebase:
- `get_current_user` decodes/validates access token
- `get_db` provides async DB session
- ownership helpers like `get_car_or_404` prevent repetition and leaks

Why this is good:
- less duplication in routes
- consistent auth behavior everywhere
- easier testing and mocking

## 7) Security Model: Authentication vs Authorization

## Authentication
Question: who is calling?

- JWT bearer token is decoded in `get_current_user`.
- `decode_token(..., expected_type="access")` ensures token type safety.

## Authorization
Question: can this user access this resource?

CarIQ uses ownership-scoped queries in services:
- every user-owned fetch includes resource ID + `user_id` in same query
- missing and not-owned both return 404

This avoids user-enumeration leaks (important security posture).

## 8) Database Design Mental Model

Core entities:
- user
- car
- diagnosis conversation + messages + result
- maintenance schedules + events
- reminders feed rows
- observability rows for LLM/external calls

Patterns used:
- UUID primary keys
- timezone-aware timestamps
- explicit indexes on query-heavy paths
- check constraints for enum-like text values
- cascade deletes for ownership cleanup

Important distinction:
- ORM models define schema intent
- Alembic migration files define schema change history

## 9) Migrations: How Schema Changes Safely

Normal workflow:
1. Edit a model in `app/models`.
2. Run migration autogeneration.
3. Review generated revision carefully.
4. Apply migration locally.
5. Run tests.

Why review matters:
- autogeneration is helpful, but not perfect
- constraints/indexes/defaults still need human validation

## 10) Domain Deep Dive: Auth

Files:
- `app/routers/auth.py`
- `app/services/auth.py`
- `app/core/security.py`

Flow summary:
- signup: create user with bcrypt hash
- login: verify credentials, issue access/refresh
- refresh: validate refresh token type, issue new token pair

Design points:
- password hashes only, never raw password persistence
- explicit token type check reduces security bugs

## 11) Domain Deep Dive: Cars

Files:
- `app/routers/cars.py`
- `app/services/cars.py`
- `app/models/cars.py`

Flow summary:
- list/create/get/update/delete user-owned cars
- car maintenance listing/creation through car-scoped endpoints

Design points:
- ownership check included in same SQL predicate
- DB check constraints guard invalid year/mileage/type combos

## 12) Domain Deep Dive: Diagnosis (AI Orchestration)

This is the most advanced part of the backend.

Files:
- `app/routers/diagnoses.py`
- `app/services/diagnosis/pipeline.py`
- `app/services/diagnosis/store.py`
- `app/services/diagnosis/claude_client.py`
- `app/services/diagnosis/quota.py`
- `app/services/diagnosis/llm_logging.py`

## Conversation lifecycle
1. Client creates diagnosis thread.
2. Backend snapshots context:
   - car context from owned car
   - user context from user profile
3. Client sends turn message.
4. Backend appends user message first.
5. Pipeline calls model and parses structured output.
6. Safety and budget enforcement run.
7. Assistant outcome is persisted.
8. SSE event is streamed back.

## Why SSE
Diagnosis turns are conversational and model-latency sensitive. SSE offers server-to-client push over HTTP without full websocket complexity.

## Spend and quota guardrails
- monthly free-tier quota reservation (`UsageCounter` upsert)
- global daily spend cap (`llm_calls` aggregate)

## Prompt integrity
- prompt file is loaded and hashed
- diagnosis row stores prompt version/hash snapshot
- results can be tied back to exact prompt state

## 13) Domain Deep Dive: Maintenance

Files:
- `app/routers/maintenance.py`
- `app/services/maintenance/store.py`
- `app/services/maintenance/projection.py`

Core idea:
A schedule has a next due date (and possibly mileage). Completing maintenance rolls the schedule forward using configurable policy.

Projection inputs include:
- interval months
- interval miles
- annual mileage rate
- roll policy
- strategy-specific settings

Roll policies:
- from completion date
- from original due date (with grace logic)
- custom strategy

Design insight:
This is a domain engine inside the backend. Keeping it in service code (not route code) makes it testable and reusable.

## 14) Domain Deep Dive: Reminders Feed

There are two concerns:
1. producing reminder rows (background jobs)
2. serving reminder rows to users (feed API)

Feed API files:
- `app/routers/reminders.py`
- `app/services/maintenance/feed.py`

Behavior:
- list reminders + unread count
- mark one read
- mark all read

Denormalization choice:
`reminder_notifications` stores `user_id` directly for fast reads, avoiding extra joins per feed call.

## 15) Background Jobs: Reliability by Design

Worker config:
- `app/worker.py`

Jobs:
- `scan_due_reminders` (cron scanner)
- `notify_reminder` (per-schedule notifier)

Pattern used: scan-and-fan-out
- scanner identifies due schedules
- each schedule becomes independent job
- retries and failures are isolated

Idempotency detail:
- notification sends only when `should_notify` says yes
- notification insert + `last_notified_at` update are same transaction
- rollback on failure keeps state consistent

This is a textbook at-least-once-safe design.

## 16) Observability: Instrument, But Don’t Break Product

Observability components:
- Sentry for exceptions and release/environment context
- Logfire for tracing and instrumentation
- DB rows for LLM/external call metrics

Critical design decision:
Telemetry writes are best-effort. If observability write fails, feature path should continue.

Why:
- user-facing correctness beats metrics completeness
- broken telemetry should not create user outage

## 17) Async Programming in Practice

Where async appears:
- FastAPI endpoints (`async def`)
- SQLAlchemy session calls (`await session.execute(...)`)
- background jobs (`async def` job handlers)
- LLM/external network calls

Why async helps:
- better concurrency for I/O-heavy workloads
- avoids blocking worker threads/processes during network waits

Common pitfalls to avoid:
- mixing sync DB drivers in async code
- long CPU-heavy code inside request coroutine
- sharing sessions across tasks incorrectly

## 18) Testing Strategy and What It Teaches

Test layers:
- API integration behavior
- service/business logic
- worker wiring and job idempotency
- startup validations

Why this is a strong setup:
- API tests validate HTTP contract and dependency graph
- service tests validate core logic quickly
- job tests validate retries/transactional safety

If you are learning backend quality, spend time in:
- `tests/jobs/test_reminders.py`

It demonstrates practical reliability patterns very clearly.

## 19) Conventions You Should Keep

When adding or changing backend behavior:
- keep routers thin
- keep business logic in services
- enforce ownership in query predicates
- map domain errors to explicit HTTP codes
- preserve snake_case API fields
- add tests for both happy path and edge/error path
- update schemas and regenerate shared types if contract changes

## 20) Hands-On Learning Path (Suggested)

If you are new, follow this progression:

1. Run the stack:
   - `just db-up`
   - `just api`

2. Hit `/health` and inspect logs.

3. Read auth flow end to end:
   - router -> service -> security

4. Read cars flow end to end:
   - create/list/update/get and ownership checks

5. Read one diagnosis turn end to end:
   - route -> pipeline -> model call -> persistence -> SSE

6. Read reminders job flow:
   - worker config -> scan -> notify -> feed API

7. Create a tiny feature branch:
   - add one field to a schema/model
   - migration + tests + type generation

This sequence gives you a complete backend mental model quickly.

## 21) Practical Command Reference

From repository root:

```bash
just db-up
just api
just test-api
just migrate
just migration "describe change"
```

Run worker (common forms):

```bash
cd apps/api
uv run python -m arq app.worker.WorkerSettings
```

or

```bash
uv run --project apps/api python -m arq app.worker.WorkerSettings
```

If import resolution fails:

```bash
PYTHONPATH=apps/api uv run --project apps/api python -m arq app.worker.WorkerSettings
```

## 22) Glossary (Fast Read)

- Router: HTTP endpoint definitions
- Dependency: reusable request-time function (auth/db/guards)
- Service layer: domain/business logic
- ORM model: Python class mapped to DB table
- Migration: versioned schema change script
- SSE: server-sent events, one-way stream server -> client
- Idempotent: safe to run repeatedly without duplicate side effects
- At-least-once delivery: job may execute more than once, so handlers must be safe

## 23) Final Takeaway

CarIQ backend is a practical example of modern backend engineering where:
- correctness and ownership boundaries are explicit
- domain logic lives in testable service modules
- reliability is designed into background processing
- AI features include guardrails for cost, quota, safety, and traceability

If you learn this codebase deeply, you will learn patterns that transfer to most production backends.
