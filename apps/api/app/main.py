# CarIQ FastAPI application entry point.

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import configure_logging
from app.routers import auth, cars, chat, diagnoses, garages, reminders, vehicle_catalogue
from app.core.observability import init_logfire, init_sentry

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
app.include_router(reminders.router)
app.include_router(garages.router)
app.include_router(chat.router)
app.include_router(vehicle_catalogue.router)

@app.get("/debug-sentry")
async def debug_sentry() -> None:
    raise RuntimeError("Sentry API test")


@app.get("/health", tags=["meta"])
async def health() -> dict[str, str]:
    """Liveness check used by Railway and CI."""
    return {"status": "ok"}
