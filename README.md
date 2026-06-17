# CarIQ

AI-powered car companion app for the UK & Ireland market. CarIQ lets drivers diagnose fault codes with AI, track maintenance, find nearby garages, and stay on top of reminders — all in one place.

## Prerequisites

| Tool | Version |
|------|---------|
| Node.js | ≥ 20.19.4 |
| Python | 3.12 |
| uv | latest (`pip install uv` or `brew install uv`) |
| Supabase CLI | latest (`brew install supabase/tap/supabase`) |
| Expo CLI | comes with `npx expo` — no global install needed |

## Setup

```bash
# 1. Clone and enter the repo
git clone <repo-url> cariq && cd cariq

# 2. Start the local Supabase stack (Postgres :54322, API :54321, Studio :54323)
make db-up

# 3. Apply migrations and load seed data
make db-reset

# 4. Install all deps (API + mobile)
make setup

# 5. Copy and fill in environment files
cp apps/api/.env.example apps/api/.env
cp apps/mobile/.env.example apps/mobile/.env.local
# Edit both files — see "Environment checklist" below
```

## Running locally

In separate terminals:

```bash
make dev-api     # FastAPI on http://localhost:8000
make dev-mobile  # Expo DevTools — scan QR with Expo Go or press i/a for simulators
```

> **Physical device:** your device cannot reach `localhost`. Set `EXPO_PUBLIC_API_URL` to your machine's LAN IP, e.g. `http://192.168.1.42:8000`.

## Supabase local workflow

```bash
make db-up       # start containers
make db-down     # stop containers
make db-reset    # drop + recreate + run all migrations + seed (safe to run freely)
make db-studio   # open Studio in browser at :54323
```

Migrations live in `supabase/migrations/`. Create a new one with:

```bash
supabase migration new <name>
```

Then edit the generated SQL file and run `make db-reset` to apply.

## Environment checklist

### apps/api/.env

| Variable | Where to find it |
|----------|-----------------|
| `DATABASE_URL` | Defaults to local Supabase Postgres |
| `SUPABASE_URL` | `supabase status` → API URL |
| `SUPABASE_ANON_KEY` | `supabase status` → anon key |
| `SUPABASE_SERVICE_KEY` | `supabase status` → service_role key |
| `SUPABASE_JWT_SECRET` | `supabase status` → JWT secret |
| `ANTHROPIC_API_KEY` | console.anthropic.com |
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
| `EXPO_PUBLIC_SUPABASE_URL` | Same as above |
| `EXPO_PUBLIC_SUPABASE_ANON_KEY` | Same as above |

## Architecture overview

```
apps/mobile      Expo SDK 56 — React Native, expo-router, TypeScript strict
apps/api         FastAPI — Python 3.12, SQLAlchemy 2 async, Pydantic v2
supabase/        Migrations, config, seed — Supabase CLI managed
packages/shared-types  TS types auto-generated from Pydantic schemas
```
