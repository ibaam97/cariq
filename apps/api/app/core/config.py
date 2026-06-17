# Pydantic settings — loads all config from environment / .env file.

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Database
    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:54322/postgres"

    # Supabase
    supabase_url: str = "http://127.0.0.1:54321"
    supabase_anon_key: str = ""
    supabase_service_key: str = ""
    supabase_jwt_secret: str = ""

    # AI providers
    anthropic_api_key: str = ""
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


settings = Settings()
