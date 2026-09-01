# Contributing to CarIQ

## Branch naming

```
feat/<short-description>
fix/<short-description>
chore/<short-description>
docs/<short-description>
```

Examples: `feat/dvla-lookup-cache`, `fix/quota-reset-timezone`, `chore/update-expo-56`

## Commit style

Follow Conventional Commits:

```
<type>(<scope>): <imperative summary>

[optional body]
```

Types: `feat`, `fix`, `chore`, `docs`, `test`, `refactor`, `perf`
Scopes: `api`, `mobile`, `db`, `types`, `ci`

Keep the subject line ≤ 72 characters. No trailing period.

## Working with the database

Run `just db-reset` freely — it stops the Postgres container, drops the volume, recreates it, and re-applies all Alembic migrations. It is fast and non-destructive to anything outside the docker-compose stack. Use it whenever migrations change or you want a clean slate.

Schema changes are model-first: edit a SQLAlchemy model in `apps/api/app/models/`, then run:

```bash
just migration "describe the change"
```

Alembic diffs the models against the live DB and writes a new migration under `apps/api/alembic/versions/`. Review the generated SQL before committing, then `just migrate` to apply.

## Code style

- **Python:** ruff (linting + formatting), mypy strict. Run `make lint` before opening a PR.
- **Type checking:** from the API directory, run `uv run mypy .` for a one-off check, or run the live watcher with:

```bash
cd /Users/ibrahimayodeji/cariq
uv run python apps/api/scripts/watch_mypy.py
```

This keeps mypy running in the background and re-checks on Python file changes until you stop it with `Ctrl+C`.

- **TypeScript:** ESLint + Prettier, `strict: true`. No `any`. Run `make lint` before opening a PR.
- Every new backend endpoint must have a test in `apps/api/tests/`.
- Ownership checks go in `app/api/deps.py`. Routes never re-query after a `get_X_or_404` dep.
- All monetary amounts in pence (integers). Convert to display strings only at the UI boundary.

## Pull requests

1. Open against `main`.
2. CI must be green (`api.yml` and `mobile.yml`).
3. At least one approving review before merge.
4. Squash-merge preferred.
