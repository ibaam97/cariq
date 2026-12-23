# Pydantic settings — loads all config from environment / .env file.

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _api_env_file() -> str:
    return str(Path(__file__).resolve().parents[2] / ".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=_api_env_file(), extra="ignore")

    # Database
    database_url: str
    redis_url: str = "redis://localhost:6379"

    # Auth / JWT
    jwt_secret: str
    jwt_algorithm: str
    access_token_ttl_minutes: int
    refresh_token_ttl_days: int

    # AI providers
    anthropic_api_key: str
    diagnosis_model: str
    # Cheap model for the post-diagnosis safety judge.
    judge_model: str
    openai_api_key: str

    # Cloudflare R2
    r2_account_id: str
    r2_access_key: str
    r2_secret_key: str
    r2_bucket: str

    # External APIs
    # Server-side only: the Places key must never reach the mobile bundle.
    google_places_enabled: bool = False
    google_places_use_fixture: bool = True
    google_places_api_key: str = ""
    places_search_radius_m: int = 15_000
    places_max_results: int = 20
    dvla_api_key: str
    motorcheck_enabled: bool = False
    motorcheck_use_fixture: bool = True
    motorcheck_base_url: str = "https://api.motorcheck.ie"
    motorcheck_username: str = ""
    motorcheck_api_key: str = ""
    motorcheck_global_cap: int = 80
    motorcheck_per_user_cap: int = 2

    # Cost protection
    daily_llm_budget_pence: int

    # CORS: Expo dev servers
    cors_origins: list[str]
    
    # Sentry observability
    SENTRY_DSN: str = ""
    ENVIRONMENT: str = "local"  # "local" | "staging" | "production"
    GIT_SHA: str = "local"       # set by Railway/CI so regressions map to a deploy

    # Logfire (dev-only tracing). No token => Logfire is a no-op.
    LOGFIRE_TOKEN: str | None = None

    # Record full request/response bodies (PII risk): local dev only.
    CAPTURE_BODIES: bool = False
    


settings = Settings()  # type: ignore[call-arg]
