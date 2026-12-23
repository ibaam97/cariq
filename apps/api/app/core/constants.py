# Shared application constants. Add typed constants here; never use magic numbers inline.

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
TOKENS_PER_MTOK = 1_000_000
# Prices added with SQL take effect in running processes within this window.
LLM_PRICE_CACHE_TTL_S = 300.0

# Diagnosis model request settings (unchanged from the former provider defaults)
DIAGNOSIS_MAX_TOKENS = 1200
DIAGNOSIS_TEMPERATURE = 0.0
