# Build from the repository root:  docker build -f apps/api/Dockerfile .
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Install dependencies first for layer caching.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-group agent --no-install-project

# Then the source.
COPY packages ./packages
COPY apps/api ./apps/api
COPY apps/agent ./apps/agent
COPY alembic.ini ./
RUN uv sync --frozen --no-dev --no-group agent

ENV PATH="/opt/venv/bin:$PATH"

# Run as non-root.
RUN useradd --create-home --uid 10001 app && chown -R app:app /app
USER app

EXPOSE 8000
# Apply migrations then serve. Config comes only from environment variables.
CMD ["sh", "-c", "alembic upgrade head && uvicorn api.main:app --host 0.0.0.0 --port ${API_PORT:-8000}"]
