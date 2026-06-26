# Feature: Diagnosis Result Card

The screen the user sees when the AI finishes diagnosing. This is the most-shared, most-screenshotted surface in the app — invest in making it look right.

Depends on diagnosis chat writing `diagnosis_results` rows. Auto-saves to history log.

## Scope

- Reads a completed diagnosis and its result row
- Renders confidence, cost ranges, parts list, next-step CTA
- Auto-saves a `history_entries` row on first view (idempotent)
- Deep-link CTAs: self-fix guide (Phase 2), garage finder, parts buy links

## Schema

Table `diagnosis_results` (referenced by diagnosis chat prompt):

| Column | Type | Notes |
|---|---|---|
| diagnosis_id | uuid PK FK | one result per diagnosis |
| likely_cause | text | |
| confidence_pct | int | 0-100 |
| explanation_md | text | markdown |
| safety_critical | bool | |
| diy_cost_low_pence | int | nullable if safety_critical |
| diy_cost_high_pence | int | nullable if safety_critical |
| garage_cost_low_pence | int | required |
| garage_cost_high_pence | int | required |
| difficulty | text enum | easy, moderate, hard, expert_only |
| parts_json | jsonb | array of `{name, low_pence, high_pence, search_query}` |
| recommended_next_step | text enum | diy, garage, monitor, urgent_garage |
| created_at | timestamptz | |

Table `history_entries`:

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| car_id | uuid FK | cascade |
| entry_type | text enum | diagnosis, manual_fix, manual_expense, service |
| diagnosis_id | uuid FK | nullable, set when type=diagnosis |
| title | text | denormalised for fast list rendering |
| cost_pence | int | nullable |
| occurred_on | date | |
| notes | text | nullable |
| created_at | timestamptz | |

Unique constraint `(car_id, diagnosis_id)` where `diagnosis_id IS NOT NULL` — prevents duplicate auto-saves.

## Backend

Router `app/routers/diagnoses.py` (extend the existing one):

- `GET /diagnoses/{id}/result` — returns the result joined with diagnosis metadata. 404 if not owner or no result yet.

Service `app/services/history.py`:
- `ensure_diagnosis_history_entry(diagnosis_id)` — idempotent insert into `history_entries`. Called by the GET above on first hit.

## Mobile

Screen `apps/mobile/app/diagnoses/[id]/result.tsx`.

Layout, top to bottom:

1. **Header card** — likely cause as a one-liner, confidence as a coloured bar (red <50, amber 50-75, green >75).
2. **Safety banner** — if `safety_critical`, full-width red banner with "Do not attempt this yourself" and the legal disclaimer.
3. **Cost block** — two side-by-side cards: DIY range and garage range. DIY card is disabled/greyed if safety_critical. Format as `£X – £Y`.
4. **Explanation** — markdown rendered, monospace for any part numbers.
5. **Parts list** — collapsed by default, expand to show. Each row: part name, price range, "Buy" button that opens the affiliate link in the system browser.
6. **Next step CTA** — single big button at the bottom, label depends on `recommended_next_step`:
   - `diy` → "View self-fix guide" (disabled with "Coming soon" in MVP)
   - `garage` → "Find nearby garages"
   - `monitor` → "Set a reminder"
   - `urgent_garage` → "Find a garage now" with red styling
7. **Disclaimer footer** — imported from `apps/mobile/src/lib/legal.ts`, never inlined.

The whole screen is shareable — top-right "Share" button generates a PNG snapshot (use `react-native-view-shot`) of just the result card and uses the system share sheet. This is the viral mechanic.

## Affiliate links

Helper `apps/mobile/src/lib/affiliate.ts`:

- `buildPartLink(searchQuery: string): string` — returns the Euro Car Parts or Amazon UK affiliate URL with the search query and your affiliate tag from env.
- No hardcoded URLs in components. Always go through the helper.

## Tests

`apps/mobile/__tests__/result-card.test.tsx`:
- Safety-critical hides DIY card
- Confidence bar colour matches threshold
- Parts list expands on tap
- Next step button label and route match `recommended_next_step`

`apps/api/tests/test_history.py`:
- First GET of result writes one history entry
- Second GET writes zero (idempotent)
- Manual entry creation works

## Done when

- A completed diagnosis renders the full card on a real device
- Sharing produces a PNG that looks good in WhatsApp and iMessage
- A history entry appears automatically in the history log
- Safety-critical diagnoses cannot show DIY costs no matter what the LLM returned
