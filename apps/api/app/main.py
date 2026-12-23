# CarIQ FastAPI application entry point.

from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.llm_pricing import validate_models_priced
from app.core.logging import configure_logging
from app.core.observability import init_logfire, init_sentry
from app.db.session import AsyncSessionLocal
from app.routers import (
    auth,
    cars,
    chat,
    diagnoses,
    garages,
    maintenance,
    reminders,
    vehicle_catalogue,
    vehicle_lookup,
)
from app.services.diagnosis import prompt_loader
from app.services.maintenance.presets import validate_renewal_strategies

configure_logging()
init_sentry()

app = FastAPI(
    title="CarIQ API",
    version="0.1.0",
    description="AI car companion backend for the UK & Ireland market.",
)

init_logfire(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(cars.router)
app.include_router(diagnoses.router)
app.include_router(diagnoses.account_router)
app.include_router(maintenance.router)
app.include_router(reminders.router)
app.include_router(garages.router)
app.include_router(chat.router)
app.include_router(vehicle_catalogue.router)
app.include_router(vehicle_lookup.router)


async def run_startup_validations() -> None:
    # Keep prompt placeholder checks fail-fast at boot.
    _ = prompt_loader.PROMPT_HASH
    validate_renewal_strategies()
    async with AsyncSessionLocal() as session:
        await validate_models_priced(
            session,
            [settings.diagnosis_model, settings.judge_model],
            at=datetime.now(UTC),
        )


@app.on_event("startup")
async def startup_validate_configuration() -> None:
    await run_startup_validations()

@app.get("/debug-sentry")
async def debug_sentry() -> None:
    raise RuntimeError("Sentry API test")


@app.get("/health", tags=["meta"])
async def health() -> dict[str, str]:
    """Liveness check used by Railway and CI."""
    return {"status": "ok"}
