# Dockerfile for the CarIQ API. Deployed to Railway.

FROM python:3.12-slim

WORKDIR /app

# Install uv
RUN pip install --no-cache-dir uv

# Copy manifests first for layer caching
COPY pyproject.toml uv.lock* ./

# Install production deps only
RUN uv sync --no-dev

# Copy application source
COPY app/ ./app/

# System prompts are read from <app root>/prompts at runtime (see prompt_loader.py)
COPY prompts/ ./prompts/

EXPOSE 8000

CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
