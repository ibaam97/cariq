-- Seed data for local development. Loaded automatically by `supabase db reset`.
-- Uses Supabase's internal auth helpers to insert a test user with a known UUID.

-- ── Test user ────────────────────────────────────────────────────────────────
-- Password: Test1234! — for local dev only, never used in staging/prod.
insert into auth.users (
  id,
  email,
  encrypted_password,
  email_confirmed_at,
  created_at,
  updated_at,
  raw_app_meta_data,
  raw_user_meta_data,
  aud,
  role
) values (
  '00000000-0000-0000-0000-000000000001',
  'dev@cariq.test',
  crypt('Test1234!', gen_salt('bf')),
  now(),
  now(),
  now(),
  '{"provider":"email","providers":["email"]}',
  '{}',
  'authenticated',
  'authenticated'
) on conflict (id) do nothing;

insert into public.users (id, email, tier) values (
  '00000000-0000-0000-0000-000000000001',
  'dev@cariq.test',
  'pro'
) on conflict (id) do nothing;

-- ── Test car ─────────────────────────────────────────────────────────────────
insert into public.cars (id, user_id, registration, make, model, year, fuel_type) values (
  '00000000-0000-0000-0000-000000000002',
  '00000000-0000-0000-0000-000000000001',
  'AB12 CDE',
  'Volkswagen',
  'Golf',
  2019,
  'petrol'
) on conflict (id) do nothing;
