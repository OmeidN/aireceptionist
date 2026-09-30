# M0: Foundation

Status: AWAITING HUMAN CHECK

Plan sections to read: 3 (Tech stack), 5 (Repository structure), 6 (Data model), 11 (Instructions for the Cursor agent).

## Goal

A runnable monorepo skeleton: Docker-based local dev, Postgres with migrations for the initial data model, provider interfaces with stub implementations, and a green test suite in CI. No telephony, no LLM, no audio yet.

## Prerequisites

- None. This is the first milestone.

## Scope

In scope:
- Repository layout from plan section 5.
- Docker and `docker-compose.yml` for API + Postgres.
- `.env.example` listing every variable the project will need (leave values blank or placeholder).
- Linting, formatting, type checking, pytest, and a CI workflow.
- Alembic migrations for `tenants`, `tenant_config`, `integrations`, `calls`, `leads`, `bookings`.
- Provider interfaces in `/packages/core`: `Telephony`, `STT`, `LLM`, `TTS`, `Calendar`, each with a stub implementation.
- Minimal FastAPI app with a health endpoint.

Out of scope:
- Any real provider integration (Twilio, Deepgram, Cartesia, Google Calendar).
- Pipecat pipeline.
- Redis, queues, dashboard.

## Agent build instructions

Before starting: propose a short implementation plan for this milestone (the plan file, section 11, item 1). If nothing is ambiguous, proceed.

1. **Scaffold the repo** using the structure in plan section 5. Create `README.md`, `docker-compose.yml`, `.env.example`, `/apps/agent`, `/apps/api`, `/packages/core`, `/packages/verticals/hvac`, `/evals`, `/scripts`, `/docs`. Empty packages get an `__init__.py` and a one-line README describing their purpose.
2. **Python tooling.** Python 3.11+. Pick one dependency manager (uv or Poetry) and use it consistently. Configure `ruff` (lint + format), `mypy` (or `pyright`), and `pytest` in `pyproject.toml`. Add a `Makefile` or task runner with `lint`, `format`, `typecheck`, `test`, and `up` targets.
3. **Docker.** Write a `Dockerfile` for the API service and a `docker-compose.yml` with services `api` and `db` (Postgres 15+). The API container must read config from environment variables only. Add a healthcheck to the `db` service so `api` waits for it.
4. **Database layer.** In `/apps/api` (or `/packages/core` if shared), set up SQLAlchemy 2.x models and Alembic. Create the initial migration for all six tables in plan section 6. Use JSONB for json columns. Add `created_at` / `updated_at` where sensible. Add indexes on `tenants.phone_number` (unique), `calls.tenant_id`, `leads.tenant_id`, `bookings.tenant_id`.
5. **Credential encryption.** `integrations.encrypted_credentials` must be encrypted at rest. Implement a small `Encryptor` helper (for example Fernet from `cryptography`) keyed from an `ENCRYPTION_KEY` env var. Write a unit test that round-trips a payload and a test that fails clearly when the key is missing.
6. **Provider interfaces.** In `/packages/core/interfaces/`, define abstract base classes (or Protocols): `Telephony`, `STT`, `LLM`, `TTS`, `Calendar`. Keep them minimal; only the methods the M1-M3 milestones will need. Document each method with a docstring. Provide a `Stub*` implementation for each that returns deterministic fake data. Add a `ProviderRegistry` or factory that selects an implementation by env var (default: stubs).
7. **Config schemas.** In `/packages/core/config/`, define Pydantic models for `TenantConfig` matching plan section 6 (`services`, `service_call_fee`, `faqs`, `policies`, `vocabulary`, `emergency_rules`, `enabled_tools`). Add validation tests with valid and invalid examples.
8. **FastAPI app.** Minimal app in `/apps/api` with `GET /health` returning `{"status": "ok", "db": "ok"}` after a real DB ping. Wire the DB session dependency.
9. **Tests.** Write pytest tests for: health endpoint (using a test DB or the compose DB), Alembic migrations upgrade and downgrade cleanly, each stub provider satisfies its interface, config schema validation, encryptor.
10. **CI.** Add a GitHub Actions workflow (or equivalent) that runs lint, typecheck, and tests on every push and PR, with a Postgres service container.
11. **Docs.** `README.md` explains: prerequisites, how to copy `.env.example` to `.env`, `docker-compose up`, how to run tests, and the folder layout.
12. Fill in the **Handoff report** below.

## Automated checks (agent must pass)

- [x] `docker compose up -d --build --wait` starts `db` and `api`; `GET http://localhost:8000/health` returns `{"status":"ok","db":"ok"}`. (Verified 2026-09-30, both containers healthy.)
- [x] `alembic upgrade head` runs from a fresh DB with no errors; `alembic downgrade base` then `upgrade head` also works. (Verified against the compose DB and covered by `tests/test_db_schema.py::test_downgrade_and_upgrade_are_clean`.)
- [x] All six tables exist with the columns listed in plan section 6 (`tests/test_db_schema.py::test_all_tables_and_columns_exist`, plus ORM-vs-migration parity test).
- [x] Lint, format check, and typecheck pass with zero errors (`ruff check`, `ruff format --check`, `mypy --strict`: 30 source files, 0 issues).
- [x] `pytest` passes with zero failures and zero skipped tests (56 passed, 0 skipped).
- [ ] CI workflow runs green on the branch. **Blocked on human:** no remote exists yet. Workflow is written at `.github/workflows/ci.yml`; needs a push to GitHub to run. See manual checks.
- [x] Secret scan (`scripts/check_secrets.py`, covers `sk-`, Twilio SIDs, private key blocks, AWS/Google keys, Fernet keys) returns nothing. Also wired into CI.
- [x] `.env` is in `.gitignore` and is not committed (`git check-ignore .env` -> ignored; `git ls-files` has no `.env`).

## Manual checks (human)

Light review only. No phone or audio yet.

**Manual tasks (things only you can do):**

- [ ] Create a GitHub repository (private) and push: `git remote add origin <url>` then `git push -u origin main`. This is what makes the CI check run. Confirm both CI jobs (`checks` and `docker`) go green; if not, send the failing job log back.
- [ ] Optionally, stop or re-port your local `postgresql-x64-18` Windows service if you would rather have the compose DB on 5432. Not required: the project defaults to host port 5433 to avoid the clash.
- [ ] Keep `.env` local. It was created from `.env.example` with dev defaults and no real keys. Do not fill in provider keys yet (M1 will tell you which ones).

**Manual checks (review):**

- [ ] Clone fresh into a different folder, follow only the README, and get `docker compose up -d --build --wait` plus `http://localhost:8000/health` working without asking the agent anything. If a step was missing from the README, send it back.
- [ ] Skim the provider interfaces in `packages/core/interfaces/`. Confirm they are small and do not leak provider-specific types (no Twilio or Deepgram objects in the signatures). Flag anything you want renamed before M1 builds on them.
- [ ] Confirm `.env.example` lists every variable you expect to need (Twilio, Deepgram, LLM, Cartesia, Google, DB, encryption key) even though they are unused for now.
- [ ] Review the config schema in `packages/core/config/tenant.py` and confirm the defaults match how you think about a tenant (e.g. urgent-case thresholds `no_heat_urgent_below_f = 40`, `no_ac_urgent_above_f = 90`; default after-hours urgent action is `take_message`).
- [ ] Review the three decisions listed in the handoff report and say yes/no to each.

## Exit criteria

All automated checks pass, human review has no blocking comments, handoff report is filled in. Set Status to `DONE`. Only then start M1.

## Handoff report

- **Completed on:** 2026-09-30 (automated checks). Awaiting human checks.
- **What works:**
  - Monorepo per plan section 5. Import names: `core` (packages/core), `hvac` (packages/verticals/hvac), `api`, `agent`. Managed with `uv` (`pyproject.toml` + `uv.lock`), hatchling build.
  - `docker compose up -d --build --wait` brings up Postgres 16 and the API (python:3.12-slim, non-root, runs `alembic upgrade head` then uvicorn). `/health` does a real `SELECT 1` and returns 503 + `{"status":"degraded","db":"error"}` when the DB is down.
  - Alembic migration `0001` creates `tenants`, `tenant_config`, `integrations`, `calls`, `leads`, `bookings` (UUID PKs, JSONB json columns, tz-aware timestamps, unique `tenants.phone_number`, tenant-scoped indexes, cascading FKs). Up/down/up verified.
  - `core.interfaces`: `Telephony`, `STT`, `LLM`, `TTS`, `Calendar` ABCs with small dataclasses (`InboundCall`, `Transcript`, `Message`, `ToolSpec`, `ToolCall`, `LLMChunk`, `Slot`, `BookingResult`). Deterministic stubs for all five in `core.providers.stubs`. `ProviderRegistry` selects by `*_PROVIDER` env var, defaults to `stub`, fails loudly on unknown names.
  - `core.config`: Pydantic v2 schemas `TenantConfig`, `Service`, `Faq`, `EmergencyRules`, `BusinessHours`, `ServiceArea`, plus `KNOWN_TOOLS`. `extra="forbid"` everywhere.
  - `core.crypto.Encryptor` (Fernet) keyed from `ENCRYPTION_KEY`; clear error when missing.
  - Tooling: ruff (lint + format), mypy strict, pytest (56 tests, DB tests fail rather than skip when Postgres is absent), `scripts/check_secrets.py`, `Makefile`, GitHub Actions CI (`checks` job with Postgres service; `docker` job that builds the image, runs compose, and curls `/health`).
- **What is untested or partially tested:**
  - CI has never actually run (no remote yet). It is a straightforward translation of the local commands, but expect the first push to shake out something small (most likely the `docker` job's `--wait` timing).
  - `Encryptor` is not yet used by any code path (no integrations are written until M3). The `integrations` table exists and the helper is unit-tested.
  - Stubs are tested for interface conformance and behavior, but no real adapter exists yet, so the interfaces have not been validated against a real SDK (M1 will do that and may adjust signatures).
- **Known issues:**
  - A locally installed PostgreSQL 18 service on this machine occupies port 5432, so the compose DB is published on host port **5433** (configurable via `POSTGRES_HOST_PORT`). All defaults (`.env.example`, settings, tests) use 5433. CI uses 5432 explicitly because the runner has no conflicting service.
  - Starlette emits a deprecation warning recommending `httpx2` for `TestClient`. Cosmetic; can be addressed by swapping the `httpx` dev dependency for `httpx2` if you want a warning-free run.
  - Windows without `make`: use the `uv run ...` commands from the README table instead of `make check`.
- **Decisions needed from the owner:**
  1. **Sync vs async database layer.** M0 uses a synchronous SQLAlchemy engine (psycopg3) for the API, which is the simplest option and fine for FastAPI. The agent pipeline (M1+, asyncio/Pipecat) will need an async session or a thread-offloaded sync session for call logging. Default plan if you say nothing: keep sync in the API, add an async engine in the agent in M1.
  2. **Python version in containers/CI.** Local machine has 3.13; Docker and CI pin 3.12 for library compatibility (Pipecat and audio libs lag). `requires-python >= 3.11`. OK?
  3. **Repository hosting.** CI is written for GitHub Actions. If you prefer Cursor Origin or another host, the workflow needs porting.
- **Commands to reproduce the automated checks:**
  ```
  uv sync
  docker compose up -d --build --wait
  curl http://localhost:8000/health              # {"status":"ok","db":"ok"}
  uv run ruff check . && uv run ruff format --check . && uv run mypy
  uv run python scripts/check_secrets.py
  uv run pytest -q                               # 56 passed
  uv run alembic downgrade base && uv run alembic upgrade head
  git check-ignore .env                          # prints .env
  ```
  On this machine, prefix uv with the launcher: `py -m uv ...`.
