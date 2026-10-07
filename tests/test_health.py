from __future__ import annotations

import api.db as db
import pytest
from api.main import app
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.db


def test_health_ok_with_real_db(
    db_url: str, migrated_engine: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    del migrated_engine  # schema must exist; the request itself uses the async engine
    engine = create_async_engine(db_url)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    try:
        with TestClient(app) as client:
            r = client.get("/health")
        assert r.status_code == 200
        assert r.json() == {"status": "ok", "db": "ok"}
    finally:
        # TestClient is sync; dispose on a throwaway loop.
        import asyncio

        asyncio.run(engine.dispose())


def test_health_reports_db_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = create_async_engine(
        "postgresql+psycopg://nobody:nope@127.0.0.1:1/none",
        connect_args={"connect_timeout": 1},
    )
    monkeypatch.setattr(db, "get_engine", lambda: broken)
    try:
        with TestClient(app) as client:
            r = client.get("/health")
        assert r.status_code == 503
        assert r.json() == {"status": "degraded", "db": "error"}
    finally:
        import asyncio

        asyncio.run(broken.dispose())
