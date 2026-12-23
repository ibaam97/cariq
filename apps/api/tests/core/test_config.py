import importlib
import sys


def test_settings_read_env_from_api_directory(monkeypatch, tmp_path) -> None:
    monkeypatch.chdir(tmp_path)

    for env_name in [
        "DATABASE_URL",
        "REDIS_URL",
        "JWT_SECRET",
        "JWT_ALGORITHM",
        "ACCESS_TOKEN_TTL_MINUTES",
        "REFRESH_TOKEN_TTL_DAYS",
        "ANTHROPIC_API_KEY",
        "DIAGNOSIS_MODEL",
        "JUDGE_MODEL",
        "OPENAI_API_KEY",
        "R2_ACCOUNT_ID",
        "R2_ACCESS_KEY",
        "R2_SECRET_KEY",
        "R2_BUCKET",
        "GOOGLE_PLACES_API_KEY",
        "DVLA_API_KEY",
        "DAILY_LLM_BUDGET_PENCE",
        "CORS_ORIGINS",
    ]:
        monkeypatch.delenv(env_name, raising=False)

    sys.modules.pop("app.core.config", None)

    module = importlib.import_module("app.core.config")
    settings = module.Settings()

    assert settings.database_url == "postgresql+asyncpg://postgres:postgres@localhost:5432/cariq"
    assert settings.redis_url == "redis://localhost:6379"
