"""Shared fixtures.

Database tests use TEST_DATABASE_URL (default: a `aireceptionist_test` database on the
local compose Postgres). The fixture creates that database if needed, runs Alembic to
head, and drops all tables at the end of the session. Tests are never skipped: if the
database is unreachable they fail with a clear message.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import api.event_loop  # noqa: F401  # selector loop before TestClient connects
import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_TEST_URL = "postgresql+psycopg://postgres:postgres@localhost:5433/aireceptionist_test"


def _test_db_url() -> str:
    return os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_URL)


def _ensure_database(url: str) -> None:
    """Create the test database if it does not exist (connects to the maintenance DB)."""
    parsed = make_url(url)
    admin = create_engine(parsed.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conn:
            exists = conn.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": parsed.database}
            ).scalar()
            if not exists:
                conn.execute(text(f'CREATE DATABASE "{parsed.database}"'))
    except Exception as exc:  # noqa: BLE001
        pytest.fail(
            f"Cannot reach Postgres at {parsed.set(password='***')}. "
            "Start it with `docker compose up -d db` or set TEST_DATABASE_URL. "
            f"Error: {exc}"
        )
    finally:
        admin.dispose()


def run_alembic(*args: str, db_url: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "-x", f"db_url={db_url}", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture(scope="session")
def db_url() -> str:
    url = _test_db_url()
    _ensure_database(url)
    return url


@pytest.fixture(scope="session")
def migrated_engine(db_url: str) -> Iterator[Engine]:
    """A clean, migrated test database for the whole session."""
    down = run_alembic("downgrade", "base", db_url=db_url)
    assert down.returncode == 0, down.stderr
    up = run_alembic("upgrade", "head", db_url=db_url)
    assert up.returncode == 0, up.stderr
    engine = create_engine(db_url)
    yield engine
    engine.dispose()
    run_alembic("downgrade", "base", db_url=db_url)


@pytest.fixture
def fernet_key() -> str:
    from cryptography.fernet import Fernet

    return Fernet.generate_key().decode()
