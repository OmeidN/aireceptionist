# M0: Foundation

Status: IN PROGRESS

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

- [ ] `docker-compose up -d` starts `db` and `api`; `curl http://localhost:<port>/health` returns `{"status":"ok","db":"ok"}`.
- [ ] `alembic upgrade head` runs from a fresh DB with no errors; `alembic downgrade base` then `upgrade head` also works.
- [ ] All six tables exist with the columns listed in plan section 6 (write a test that introspects the schema).
- [ ] Lint, format check, and typecheck pass with zero errors.
- [ ] `pytest` passes with zero failures and zero skipped tests.
- [ ] CI workflow runs green on the branch.
- [ ] `git grep` for common secret patterns (`sk-`, `AC[0-9a-f]{32}`, `BEGIN PRIVATE KEY`) returns nothing outside `.env.example` placeholders.
- [ ] `.env` is in `.gitignore` and is not committed.

## Manual checks (human)

Light review only. No phone or audio yet.

- [ ] Clone fresh, follow only the README, and get `docker-compose up` plus the health endpoint working without asking the agent anything. If a step was missing from the README, send it back.
- [ ] Skim the provider interfaces in `/packages/core/interfaces`. Confirm they are small and do not leak provider-specific types (no Twilio or Deepgram objects in the signatures).
- [ ] Confirm `.env.example` lists every variable you expect to need (Twilio, Deepgram, LLM, Cartesia, Google, DB, encryption key) even though they are unused for now.

## Exit criteria

All automated checks pass, human review has no blocking comments, handoff report is filled in. Set Status to `DONE`. Only then start M1.

## Handoff report

- Completed on:
- What works:
- What is untested or partially tested:
- Known issues:
- Decisions needed from the owner:
- Commands to reproduce the automated checks:
