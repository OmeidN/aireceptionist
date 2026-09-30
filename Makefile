# Developer tasks. On Windows without make, run the `uv run ...` commands directly (see README).
.PHONY: install lint format typecheck secrets test check up down logs migrate

install:
	uv sync

lint:
	uv run ruff check .

format:
	uv run ruff format .
	uv run ruff check --fix .

typecheck:
	uv run mypy

secrets:
	uv run python scripts/check_secrets.py

test:
	uv run pytest

# Everything CI runs.
check: lint typecheck secrets test
	uv run ruff format --check .

up:
	docker compose up -d --build --wait

down:
	docker compose down

logs:
	docker compose logs -f api

migrate:
	uv run alembic upgrade head
