# HVAC AI Receptionist

Multi-tenant AI phone receptionist for HVAC companies. It answers inbound calls, answers common questions from the tenant's FAQ, collects validated lead details, handles emergencies with a scripted protocol, and books appointments on the tenant's calendar.

- Product and architecture: [`hvac-ai-receptionist-build-plan.md`](hvac-ai-receptionist-build-plan.md)
- Execution checklist: [`milestones/`](milestones/README.md)

## Prerequisites

- Docker Desktop (or Docker Engine + Compose v2)
- Python 3.11+ and [uv](https://docs.astral.sh/uv/) for local development (`pip install uv` works)
- Optional: `make`

## Quick start

```bash
cp .env.example .env            # Windows PowerShell: Copy-Item .env.example .env
docker compose up -d --build --wait
curl http://localhost:8000/health
# {"status":"ok","db":"ok"}
```

The `api` container applies Alembic migrations on start, then serves FastAPI on `API_PORT` (default 8000). Postgres is exposed on `localhost:5433` (not 5432, so it never conflicts with a Postgres already installed on your machine; change with `POSTGRES_HOST_PORT`).

## Local development

```bash
uv sync                              # creates .venv and installs everything (incl. dev tools)
docker compose up -d db              # only the database
uv run alembic upgrade head          # migrate the dev database
uv run uvicorn api.main:app --reload # API on http://localhost:8000
uv run uvicorn agent.app:app --port 8001 # voice agent on http://localhost:8001
```

`uv` uses Python 3.12 (see `.python-version`), which is also the version in Docker and CI.

### A local call without a phone

With the database up and migrations applied, start the agent (stub providers need no API keys) and play a tone into it:

```bash
uv run uvicorn agent.app:app --port 8001
uv run python scripts/simulate_call.py --url ws://localhost:8001/ws
```

A real phone call needs `TELEPHONY_PROVIDER=twilio`, `STT_PROVIDER=deepgram`, `LLM_PROVIDER=openai`, `TTS_PROVIDER=cartesia`, the keys in `.env.example`, and `PUBLIC_BASE_URL` set to an https tunnel (ngrok) that Twilio can reach. Point the Twilio number's voice webhook at `https://<tunnel>/twilio/voice` (HTTP POST).

### Checks

| Task | Command |
|---|---|
| Lint | `uv run ruff check .` |
| Format | `uv run ruff format .` |
| Type check | `uv run mypy` |
| Secret scan | `uv run python scripts/check_secrets.py` |
| Tests | `uv run pytest` |
| All of the above | `make check` |

Tests that touch the database use `TEST_DATABASE_URL` (default: `aireceptionist_test` on the local compose Postgres at `localhost:5433`). The test session creates that database if missing, migrates it to head, and downgrades at the end. If Postgres is not reachable the DB tests **fail** (they do not skip) with a message telling you to run `docker compose up -d db`.

### Environment variables

All configuration is read from environment variables. `.env.example` lists every variable the project uses across all milestones; copy it to `.env` and fill in what the current milestone needs. `.env` is git-ignored. Never commit real keys.

Generate an `ENCRYPTION_KEY` (used to encrypt integration credentials at rest):

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### Database migrations

```bash
uv run alembic revision --autogenerate -m "describe change"
uv run alembic upgrade head
uv run alembic downgrade -1
```

Migrations live in `apps/api/alembic/versions/`. ORM models are in `apps/api/models.py`; JSON columns are validated by the schemas in `packages/core/config`.

## Repository layout

```
apps/
  agent/       Pipecat pipeline, conversation manager, tools (M1+)
  api/         FastAPI: tenants, calls, leads, bookings, webhooks; Alembic migrations
  dashboard/   Next.js + Tailwind dashboard (M7)
packages/
  core/        Shared interfaces (Telephony, STT, LLM, TTS, Calendar), stubs, registry,
               config schemas, encryption. Import as `core`.
  verticals/
    hvac/      HVAC prompt, intake flow, emergency rules. Import as `hvac`.
evals/         Simulated-caller test suite (M5)
scripts/       Dev and ops scripts
docs/          Additional documentation
tests/         pytest suite
milestones/    Per-milestone build instructions and checks
```

### Provider interfaces

Every external provider sits behind a small abstract class in `packages/core/interfaces/`. Concrete adapters (Twilio, Deepgram, Cartesia, Google Calendar) are added in later milestones inside `apps/agent/adapters/` and registered with `core.providers.ProviderRegistry`. Selection is by environment variable (`STT_PROVIDER=deepgram`, etc.); the default everywhere is `stub`, which needs no keys.

## Working on milestones

Follow [`milestones/README.md`](milestones/README.md). One milestone at a time; do not start the next until the current one's automated and manual checks pass.
