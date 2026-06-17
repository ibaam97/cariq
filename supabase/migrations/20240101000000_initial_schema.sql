-- Initial schema for CarIQ.
-- Creates all core tables with RLS enabled (bypassed by service role key in app layer).

-- Reusable trigger function for updated_at maintenance
create or replace function set_updated_at()
returns trigger language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

-- ── Users ────────────────────────────────────────────────────────────────────
-- Mirrors auth.users; we store only the extra application fields here.
create table if not exists public.users (
  id              uuid primary key references auth.users(id) on delete cascade,
  email           text not null,
  tier            text not null default 'free' check (tier in ('free', 'pro')),
  expo_push_token text,
  quota_month     text,          -- YYYY-MM; resets quota counter when month changes
  diagnoses_this_month int not null default 0,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create trigger users_updated_at
  before update on public.users
  for each row execute function set_updated_at();

alter table public.users enable row level security;

create policy "Users can read/write own row"
  on public.users for all
  using (auth.uid() = id)
  with check (auth.uid() = id);

-- ── Cars ─────────────────────────────────────────────────────────────────────
create table if not exists public.cars (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references public.users(id) on delete cascade,
  registration text not null,
  make         text,
  model        text,
  year         int,
  fuel_type    text,
  engine_cc    int,
  colour       text,
  dvla_raw     jsonb,           -- raw DVLA API response cached here
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);

create index if not exists cars_user_id_idx on public.cars(user_id);

create trigger cars_updated_at
  before update on public.cars
  for each row execute function set_updated_at();

alter table public.cars enable row level security;

create policy "Users can manage own cars"
  on public.cars for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- ── Diagnoses ─────────────────────────────────────────────────────────────────
create table if not exists public.diagnoses (
  id              uuid primary key default gen_random_uuid(),
  user_id         uuid not null references public.users(id) on delete cascade,
  car_id          uuid not null references public.cars(id) on delete cascade,
  fault_codes     text[],
  symptom_text    text,
  media_urls      text[],
  result_json     jsonb,
  prompt_version  text,
  prompt_hash     text,
  cost_pence_low  int,           -- estimate range: low (pence)
  cost_pence_high int,           -- estimate range: high (pence)
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create index if not exists diagnoses_user_id_idx on public.diagnoses(user_id);
create index if not exists diagnoses_car_id_idx  on public.diagnoses(car_id);

create trigger diagnoses_updated_at
  before update on public.diagnoses
  for each row execute function set_updated_at();

alter table public.diagnoses enable row level security;

create policy "Users can manage own diagnoses"
  on public.diagnoses for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- ── Reminders ────────────────────────────────────────────────────────────────
create table if not exists public.reminders (
  id          uuid primary key default gen_random_uuid(),
  user_id     uuid not null references public.users(id) on delete cascade,
  car_id      uuid not null references public.cars(id) on delete cascade,
  type        text not null,    -- e.g. 'mot', 'service', 'tyre', 'tax'
  due_at      timestamptz,
  due_mileage int,
  notes       text,
  is_done     boolean not null default false,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create index if not exists reminders_user_id_idx on public.reminders(user_id);

create trigger reminders_updated_at
  before update on public.reminders
  for each row execute function set_updated_at();

alter table public.reminders enable row level security;

create policy "Users can manage own reminders"
  on public.reminders for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- ── Chat messages ─────────────────────────────────────────────────────────────
create table if not exists public.messages (
  id           uuid primary key default gen_random_uuid(),
  user_id      uuid not null references public.users(id) on delete cascade,
  car_id       uuid references public.cars(id) on delete cascade,
  diagnosis_id uuid references public.diagnoses(id) on delete set null,
  role         text not null check (role in ('user', 'assistant')),
  content      text not null,
  created_at   timestamptz not null default now(),
  updated_at   timestamptz not null default now()
);

create index if not exists messages_user_id_idx on public.messages(user_id);

create trigger messages_updated_at
  before update on public.messages
  for each row execute function set_updated_at();

alter table public.messages enable row level security;

create policy "Users can manage own messages"
  on public.messages for all
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- ── LLM call log ──────────────────────────────────────────────────────────────
create table if not exists public.llm_calls (
  id             uuid primary key default gen_random_uuid(),
  user_id        uuid references public.users(id) on delete set null,
  feature        text not null,
  model          text not null,
  prompt_version text,
  prompt_hash    text,
  input_tokens   int,
  output_tokens  int,
  cost_pence     int,
  latency_ms     int,
  status         text not null default 'ok',
  created_at     timestamptz not null default now(),
  updated_at     timestamptz not null default now()
);

create trigger llm_calls_updated_at
  before update on public.llm_calls
  for each row execute function set_updated_at();

-- Service role only — no RLS policy for users.
alter table public.llm_calls enable row level security;

-- ── External API call log ─────────────────────────────────────────────────────
create table if not exists public.external_api_calls (
  id          uuid primary key default gen_random_uuid(),
  service     text not null,    -- 'dvla', 'google_places', 'obd', etc.
  endpoint    text,
  status_code int,
  latency_ms  int,
  cached      boolean not null default false,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create trigger external_api_calls_updated_at
  before update on public.external_api_calls
  for each row execute function set_updated_at();

alter table public.external_api_calls enable row level security;
