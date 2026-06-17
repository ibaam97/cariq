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

Run `make db-reset` freely — it drops, recreates, runs all migrations, and loads seed data. It is fast and non-destructive to anything outside your local Supabase container. Use it whenever migrations change or you want a clean slate.

Never hand-write or commit Alembic migrations. All schema changes are SQL files created with:

```bash
supabase migration new <name>
```

## Code style

- **Python:** ruff (linting + formatting), mypy strict. Run `make lint` before opening a PR.
- **TypeScript:** ESLint + Prettier, `strict: true`. No `any`. Run `make lint` before opening a PR.
- Every new backend endpoint must have a test in `apps/api/tests/`.
- Ownership checks go in `app/api/deps.py`. Routes never re-query after a `get_X_or_404` dep.
- All monetary amounts in pence (integers). Convert to display strings only at the UI boundary.

## Pull requests

1. Open against `main`.
2. CI must be green (`api.yml` and `mobile.yml`).
3. At least one approving review before merge.
4. Squash-merge preferred.
