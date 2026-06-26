# Feature: Car Profile

The foundation of CarIQ. Every other feature depends on the car profile. Build in order: migration → schemas + deps → model + service → router → DVLA lookup → mobile.

Service role + app-layer ownership: the backend connects as service role, RLS is defence-in-depth, and every service function takes `user_id` and filters by it. Not-found and not-owned both return 404.

## Scope
A user has one or more cars (one-to-many from day one). Each car captures enough for the AI to give car-specific answers and the reminder engine to calculate due dates.

## Stage 1 — Migration (supabase/migrations/)

New timestamped SQL migration. Tables:

`cars`:
- id uuid pk default gen_random_uuid()
- user_id uuid not null references auth.users(id) on delete cascade
- make text not null
- model text not null
- year int not null check (year >= 1980 and year <= extract(year from now())::int + 1)
- mileage int check (mileage >= 0)
- fuel_type text not null check (in petrol, diesel, hybrid, phev, ev)
- last_service_date date
- tyre_date date
- nct_mot_due date
- created_at timestamptz not null default now()
- updated_at timestamptz not null default now()

`vehicle_lookups` (DVLA cache):
- registration_normalised text pk (uppercase, no spaces)
- make text, model text, year int, fuel_type text
- raw_response jsonb not null
- fetched_at timestamptz not null default now()

Indexes: cars(user_id), vehicle_lookups(fetched_at).
Reusable `set_updated_at()` trigger function + before-update trigger on cars.
RLS: enable on cars, policy `user_id = auth.uid()` for all ops. vehicle_lookups: enable RLS, service_role only.
Comment every column.
Apply with `supabase db reset`.

## Stage 2 — Schemas + deps

`app/schemas/cars.py` (Pydantic v2):
- FuelType str enum
- CarCreate (make, model, year, fuel_type required; rest optional; year bound computed at validation time, not hardcoded)
- CarUpdate (all optional; reject all-None patch)
- CarRead (all columns; from_attributes=True)
- snake_case only, no aliases

`app/api/deps.py`:
- get_current_user — verify Supabase JWT (SUPABASE_JWT_SECRET), return CurrentUser(id, email), 401 on failure, no DB hit
- get_car_or_404 — loads via service get_car_for_user, returns 404 (not 403) if missing/not-owned, comment the rule

## Stage 3 — Model + service

`app/models/cars.py` — SQLAlchemy 2.0 (Mapped/mapped_column), maps the migration exactly, no added columns.

`app/services/cars.py` — ONLY place that queries cars. Every fn takes session + user_id:
- get_car_for_user(session, car_id, user_id) -> Car | None (WHERE id AND user_id)
- list_cars_for_user(session, user_id) -> list[Car] (created_at desc)
- create_car(session, user_id, data) -> Car
- update_car(session, car_id, user_id, data) -> Car | None (reuse get_car_for_user, exclude_unset)
- delete_car(session, car_id, user_id) -> bool
Module docstring states the user_id ownership rule. No get-by-id-without-user function.

## Stage 4 — Router

`app/routers/cars.py`, prefix /cars, all depend on get_current_user, call service only:
- POST /cars -> 201 CarRead
- GET /cars -> list[CarRead]
- GET /cars/{car_id} -> CarRead via get_car_or_404 dependency
- PATCH /cars/{car_id} -> CarRead (404 if update returns None)
- DELETE /cars/{car_id} -> 204 (404 if delete returns False)
No error-swallowing try/except. Register in main.py. Provide a curl sequence + how to mint a local Supabase JWT. Cross-user test must 404 everywhere.

## Stage 5 — DVLA lookup (stub adapter)

`app/services/vehicle_lookup.py` with an adapter interface so the real DVLA call drops in when the key arrives:
- Protocol `VehicleDataProvider` with `lookup(registration) -> VehicleData | None`
- `StubVehicleProvider` returns canned data for a few test plates, None otherwise
- `DvlaVehicleProvider` — real implementation, reads DVLA_API_KEY, calls the Vehicle Enquiry Service, handles 429 and errors
- Factory picks Dvla if key present, else Stub
- Endpoint GET /vehicle-lookup?registration= — normalise (upper, no spaces), check vehicle_lookups cache (30-day TTL), call provider on miss, cache result, on 429/error return `{fallback: "manual_entry"}`, log to external_api_calls
- Tests: cache hit skips provider; 429 returns fallback; normalisation collapses "ab12 cde"/"AB12CDE"

## Stage 6 — Mobile (Expo SDK 56)

Onboarding under `app/(onboarding)/`, expo-router:
1. basics.tsx — registration plate input with lookup, or "enter manually". On lookup success prefill + skip to step 3; on fail route to manual.
2. manual.tsx — make (searchable), model (dependent), year, fuel type. Make/model from static JSON shipped with app.
3. service-info.tsx — mileage, last service, tyre date, NCT/MOT due. All optional, skip visible.
Submit creates car, stores active_car_id in expo-secure-store, navigates home.
Edit form in the More tab reuses the same components.
Dates stored as date, rendered en-GB/en-IE. Mileage integer miles. Year validated server-side.

## Done when
- Complete onboarding on a real device with a test plate, car appears in DB with looked-up fields
- Edit and delete work
- All tests pass, cross-user access returns 404
- Sentry shows zero unhandled errors
