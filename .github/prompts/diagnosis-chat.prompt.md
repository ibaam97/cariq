# Feature: AI Diagnosis Chat

The single most important feature in the app. A user describes a car problem in natural language, optionally attaches photo/video/audio, and the AI asks targeted follow-ups before producing a structured diagnosis.

This prompt covers the chat infrastructure only. The result card is a separate prompt — but the diagnosis flow ends by writing a `diagnosis_results` row, which the result card screen reads.

## Scope

- Multi-turn chat, streaming, with media attachments
- Server-enforced quota: 3 diagnoses/month free, unlimited Pro
- Car profile injected as context on every turn
- System prompt loaded from a versioned file, hash tagged onto every diagnosis row
- Final turn returns structured JSON parsed into `diagnosis_results`
- Full call logged to `llm_calls`

## Schema

Table `diagnoses`:

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| car_id | uuid FK | cascade |
| user_id | uuid FK | for quota and ownership |
| status | text enum | active, completed, abandoned |
| prompt_version | text | e.g. "diagnosis_v1" |
| prompt_hash | text | sha256 of the prompt file content |
| created_at | timestamptz | |
| completed_at | timestamptz | nullable |

Table `messages`:

| Column | Type | Notes |
|---|---|---|
| id | uuid PK | |
| diagnosis_id | uuid FK | cascade |
| role | text enum | user, assistant |
| content | text | |
| media_urls | jsonb | array of R2 URLs, default `[]` |
| created_at | timestamptz | |

Table `usage_counters`:

| Column | Type | Notes |
|---|---|---|
| user_id | uuid | |
| month | text | format "YYYY-MM" |
| diagnoses_count | int | default 0 |

Primary key `(user_id, month)`. Reset is implicit — a new month means a new row.

## System prompt

Lives at `prompts/diagnosis_v1.md` in the repo root, version controlled. Loaded into memory at app startup. SHA256 computed once at startup, written to `diagnoses.prompt_hash` on every new diagnosis row.

When the prompt file changes, bump to `diagnosis_v2.md` — never edit a version in place. The harness needs the old version reachable to compare regressions.

The prompt itself enforces:
- Ask follow-up questions before diagnosing
- Always express uncertainty
- Never give DIY guidance on brakes, steering, tyres, airbags, structural
- Final turn must be a JSON block matching the schema below
- Car profile is passed as a structured block at the top of every call

## Backend

Router `app/routers/diagnoses.py`:

- `POST /diagnoses` — create new diagnosis row, returns `{ diagnosis_id, status }`. Checks quota first, returns 402 with `{ reason: "quota_exceeded", limit: 3, used: 3 }` if free tier and out of quota.
- `POST /diagnoses/{id}/messages` — append a user message (with optional media URLs), stream the assistant response back via SSE. On stream end, write the assistant message row.
- `GET /diagnoses/{id}` — return the diagnosis + all messages
- `POST /diagnoses/{id}/media` — multipart upload, writes to R2 at `{user_id}/{car_id}/{diagnosis_id}/{uuid}.{ext}`, returns the R2 URL

Quota enforcement is a FastAPI dependency `enforce_diagnosis_quota`. It increments `diagnoses_count` only on `POST /diagnoses`, not on each message. Pro users skip the check via `requireProTier`-or-not branch.

Streaming uses Anthropic's Python SDK with `client.messages.stream()`. SSE events sent to the client:
- `delta` — text chunk
- `tool_use` — if the model uses tools (future-proofing)
- `complete` — final assembled message, includes parsed structured output if final turn
- `error` — anything went wrong, include a request_id for support

Service layer `app/services/diagnosis.py`:
- `start_diagnosis(user, car_id) -> Diagnosis`
- `send_message(diagnosis_id, content, media_urls) -> AsyncIterator[Event]`
- `parse_final_output(text) -> DiagnosisResult | None` — extracts the JSON block, validates against schema, retries the LLM once on parse failure with a "your previous response was not valid JSON, please reformat" prompt

## Structured output schema

The final turn must return JSON matching `app/schemas/diagnosis_result.py`:

```python
class DiagnosisResult(BaseModel):
    likely_cause: str  # plain English, one sentence
    confidence_pct: int  # 0-100
    explanation_md: str  # markdown, why we think this
    safety_critical: bool  # true means recommend professional, no DIY
    diy_cost_low_pence: int | None
    diy_cost_high_pence: int | None
    garage_cost_low_pence: int
    garage_cost_high_pence: int
    difficulty: Literal["easy", "moderate", "hard", "expert_only"]
    parts: list[Part]
    recommended_next_step: Literal["diy", "garage", "monitor", "urgent_garage"]

class Part(BaseModel):
    name: str
    typical_price_low_pence: int
    typical_price_high_pence: int
    search_query: str  # used to build affiliate links
```

On successful parse, write to `diagnosis_results` (separate prompt for the result card covers this table) and mark the diagnosis `completed`.

## Logging

Every call to Anthropic logs a row in `llm_calls`:
- diagnosis_id, user_id, model, prompt_version, prompt_hash
- input_tokens, output_tokens, cost_pence (computed from current Anthropic pricing in `app/core/pricing.py`)
- latency_ms, status (ok | parse_failed | api_error)

Cost cap: a daily aggregate job (or inline check) refuses new diagnoses if today's total `cost_pence` exceeds `DAILY_LLM_BUDGET_PENCE` from settings. Return 503 with `{ reason: "service_temporarily_paused" }` to clients — do not expose the budget mechanism.

## Prompt eval harness

Build this alongside the feature, not after. Location: `apps/api/evals/diagnosis/`.

- `cases.jsonl` — one case per line: `{ id, car_profile, conversation, expected }`
- `expected` includes assertions like `safety_critical: true`, `confidence_pct < 80`, `recommended_next_step: "urgent_garage"`
- `run_evals.py` — iterates cases, calls Anthropic with the current prompt, validates output, prints pass/fail with diff
- 10 cases minimum at launch. Add a case every time a real diagnosis goes wrong in production.

Run on every prompt change. Cases live in git, results don't.

## Tests

`tests/test_diagnoses.py`:
- Free user with 0 used: create succeeds, counter goes to 1
- Free user with 3 used: create returns 402
- Pro user with 100 used: create succeeds
- Quota counter rolls over on month change
- Cannot send message to another user's diagnosis (404, not 403)
- Final turn writes `diagnosis_results` row and marks diagnosis completed
- Parse failure on final turn triggers exactly one retry, then surfaces error

Mock Anthropic at the SDK boundary using a fixture that returns canned streams.

## Mobile

Chat screen under `apps/mobile/app/(tabs)/diagnose/[id].tsx`:

- Message list (FlashList for performance), user messages right-aligned, assistant left
- Streaming text appears token by token as it arrives
- Input bar at bottom with: text input, camera button, gallery button, mic button
- Media previews above the input before sending
- Header shows quota: "2 of 3 diagnoses left this month" for free, hidden for Pro
- On reaching the final structured output, navigate to the result card screen with the diagnosis_id

Media upload is two-step from mobile:
1. Upload to `POST /diagnoses/{id}/media`, get URL back
2. Send message with `media_urls: [url]`

Never base64 the media into the message payload.

Connection loss mid-stream: show inline "Connection lost, tap to retry" — do not auto-retry, the user might have stopped on purpose.

## Done when

- I can complete a real diagnosis on my phone with a photo attachment
- The result card screen loads with a parsed structured output
- The diagnosis appears in history
- A second free diagnosis works, a fourth returns the quota error
- The eval harness runs and all 10 cases pass
- `llm_calls` shows the row with correct cost
