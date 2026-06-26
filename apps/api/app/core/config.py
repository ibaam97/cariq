# Pydantic settings — loads all config from environment / .env file.

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/cariq"

    # Auth / JWT
    jwt_secret: str = "dev-only-change-me-in-env-32-bytes-minimum-for-hs256"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60
    refresh_token_ttl_days: int = 30

    # AI providers
    anthropic_api_key: str = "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"
    anthropic_diagnosis_model: str = "claude-sonnet-4-6"
    
    openai_api_key: str = ""

    # Cloudflare R2
    r2_account_id: str = ""
    r2_access_key: str = ""
    r2_secret_key: str = ""
    r2_bucket: str = "cariq-media"

    # External APIs
    google_places_key: str = ""
    dvla_api_key: str = ""

    # Cost protection
    daily_llm_budget_pence: int = 10000

    # CORS: Expo dev servers
    cors_origins: list[str] = ["http://localhost:8081", "http://localhost:19006"]
    
    # Sentry observability
    SENTRY_DSN: str = ""
    ENVIRONMENT: str = "local"  # "local" | "staging" | "production"
    GIT_SHA: str = "local"       # set by Railway/CI so regressions map to a deploy
    


settings = Settings()
