# Feature: Garage Finder

Find nearby garages via Google Places. Show ratings, distance, and (when launched from a diagnosis) the estimated cost for that specific job. Last feature in the MVP — if Phase 1 slips, this is the one to cut.

## Scope

- Backend proxies Google Places (Nearby Search + Place Details)
- Results cached by lat/lng grid square for 24h
- Mobile shows map + list toggle, deep-links to Maps for directions
- Optional `job_context` from a diagnosis adds a cost estimate to each result

## Schema

Table `garages`:

| Column | Type | Notes |
|---|---|---|
| place_id | text PK | Google's place_id |
| name | text | |
| address | text | |
| lat | float | |
| lng | float | |
| rating | float | nullable |
| user_ratings_total | int | nullable |
| phone | text | nullable |
| opening_hours_json | jsonb | nullable |
| cariq_verified | bool | default false, manual for now |
| last_fetched_at | timestamptz | |

Table `garage_lookups` (cache by area):

| Column | Type | Notes |
|---|---|---|
| grid_key | text PK | e.g. "53.34_-6.26" — lat/lng rounded to 2 decimals |
| place_ids | jsonb | array of place_ids returned |
| fetched_at | timestamptz | |

24h TTL on `garage_lookups`. The grid square approach means two users within roughly 1km share a cache hit.

## Backend

Router `app/routers/garages.py`:

- `GET /garages/nearby?lat=&lng=&job_type=` — returns list of garages
- `GET /garages/{place_id}` — full details

Service `app/services/garages.py`:

1. Compute `grid_key` from lat/lng rounded to 2dp
2. Check `garage_lookups` — if fresh, load the place_ids from `garages` and return
3. If stale or missing, call Google Places Nearby Search (type=`car_repair`, radius=5000m)
4. Upsert each result into `garages`
5. Write `garage_lookups`
6. Return enriched results

If `job_type` is provided, attach a cost estimate. For MVP, use a static lookup table `app/data/job_costs.py` mapping `job_type → (low_pence, high_pence)`. Phase 2 can make these dynamic.

Always log to `external_api_calls`. Google Places is metered — every uncached call costs money.

## Permission and location

Mobile asks for location permission **only when the user first taps "Find garages"**, never on app launch.

Rationale screen before the OS prompt: "We need your location to find garages near you. We don't track or store it." Then the OS prompt fires.

If denied: show an inline UI to enter a postcode manually. Geocode via Google Geocoding API server-side. Cache the result for the session only.

## Mobile

Screen `apps/mobile/app/garages/index.tsx`:

- Top toggle: Map / List
- Map view uses `react-native-maps` with markers. CarIQ-verified garages have a custom marker.
- List view: each row shows name, rating with star count, distance ("0.8 km"), cost estimate if job_type is set
- Tap a row → detail screen with full address, phone (tap to call), opening hours, "Get directions" (deep-links to system Maps app)
- Empty state if no results: "No garages found nearby. Try expanding your search."

Entry points:
1. From the More tab, plain "Find garages" — no `job_type`
2. From a diagnosis result card "Find nearby garages" CTA — passes `job_type` derived from the diagnosis

## Tests

`tests/test_garages.py`:
- Cached lookup does not hit Google (mock the SDK, assert call count)
- Cache key normalisation: (53.341, -6.267) and (53.347, -6.262) both → "53.34_-6.27" (or whatever the rounding yields)
- Job cost estimate attached when job_type provided
- Place details merged correctly into existing row (cariq_verified preserved on upsert)

## Gotchas

- iOS location permission strings in `Info.plist` must be specific. Generic "We need your location" gets silently denied by some users — write a clear sentence.
- Google Places billing kicks in beyond the free tier. The cache is what keeps you free. Monitor `external_api_calls` weekly.
- Don't display phone numbers as raw text — wrap in a tappable component that does `tel:` deep-link.

## Done when

- Tapping "Find garages" prompts location with a clear rationale
- Real garages near my actual location appear on the map
- Tapping "Get directions" opens Apple Maps / Google Maps with the destination set
- Same query twice in a row only hits Google once
- From a diagnosis result, the same screen shows cost estimates for that job
