# Build from the repository root:  docker build -f apps/agent/Dockerfile .
FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --group agent --no-install-project

COPY packages ./packages
COPY apps/api ./apps/api
COPY apps/agent ./apps/agent
COPY alembic.ini ./
RUN uv sync --frozen --no-dev --group agent

ENV PATH="/opt/venv/bin:$PATH"

RUN useradd --create-home --uid 10001 app && chown -R app:app /app
USER app

EXPOSE 8001
# Migrations run in the API container. This process only serves calls.
CMD ["sh", "-c", "uvicorn agent.app:app --host 0.0.0.0 --port ${AGENT_PORT:-8001}"]
