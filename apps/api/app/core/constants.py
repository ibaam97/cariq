# Shared application constants. Add typed constants here; never use magic numbers inline.

from typing import Literal

# Subscription tiers
TIER_FREE = "free"
TIER_PRO = "pro"

# Free tier monthly diagnosis quota
FREE_DIAGNOSIS_QUOTA = 5

EARTH_RADIUS_M = 6_371_000

# Garage search
PLACES_REQUEST_TIMEOUT_S = 10.0
PLACES_RETRY_BACKOFF_S = 0.5
# Searches are sent to providers rounded to 2dp (~1.1km) so precise user location
# never leaves our server.
GARAGE_QUERY_ROUNDING_DECIMALS = 2

# Safety-critical system prompt keyword list (used by post-filter)
SAFETY_CRITICAL_SYSTEMS = ["brake", "steering", "tyre", "tire", "airbag", "seatbelt", "structural"]

# LLM pricing (rates live in the llm_prices table)
# LLM costs are stored in micropence (millionths of a penny): tokens x pence-per-Mtok is
# already an exact integer in that unit, so nothing is rounded until display.
MICROPENCE_PER_PENNY = 1_000_000
# Prices added with SQL take effect in running processes within this window.
LLM_PRICE_CACHE_TTL_S = 300.0

# Diagnosis model request settings (unchanged from the former provider defaults)
DIAGNOSIS_MAX_TOKENS = 1200
DIAGNOSIS_TEMPERATURE = 0.0

# LLM feature names written to llm_calls.feature
LLM_FEATURE_DIAGNOSIS = "diagnosis"
LLM_FEATURE_SAFETY_JUDGE = "safety_judge"
# Features whose spend counts toward the global daily LLM budget.
DAILY_CAP_FEATURES = (LLM_FEATURE_DIAGNOSIS, LLM_FEATURE_SAFETY_JUDGE)

# Safety judge (runs on settings.judge_model after the keyword safety filter)
JUDGE_ATTEMPTS = 2  # one retry, only for output that fails schema validation
JUDGE_TIMEOUT_S = 8.0  # per attempt, so the judge adds at most 16s to a turn
# Room for low-effort adaptive thinking plus a short verdict.
JUDGE_MAX_TOKENS = 2048
JUDGE_EFFORT: Literal["low"] = "low"
JUDGE_REASON_MAX_CHARS = 300
