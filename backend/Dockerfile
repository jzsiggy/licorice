# licorice.ai backend — one image for both the API (uvicorn) and the Celery worker.
# The worker reuses this image with a command override in its ECS task definition:
#   celery -A app.workers.celery_app worker --loglevel=info --concurrency=2 \
#          --without-gossip --without-mingle --without-heartbeat
FROM python:3.12-slim

# uv for fast, reproducible installs from uv.lock.
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

# Install dependencies first (cached layer), then the app.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY . .
RUN uv sync --frozen --no-dev

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
