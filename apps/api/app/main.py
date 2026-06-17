# CarIQ FastAPI application entry point.

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.core.logging import configure_logging
from app.routers import cars, chat, diagnoses, garages, reminders

configure_logging()

app = FastAPI(
    title="CarIQ API",
    version="0.1.0",
    description="AI car companion backend for the UK & Ireland market.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(cars.router)
app.include_router(diagnoses.router)
app.include_router(reminders.router)
app.include_router(garages.router)
app.include_router(chat.router)


@app.get("/health", tags=["meta"])
async def health() -> dict[str, str]:
    """Liveness check used by Railway and CI."""
    return {"status": "ok"}
