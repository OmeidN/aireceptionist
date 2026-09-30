from __future__ import annotations

import api.db as db
import pytest
from api.main import app
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine

pytestmark = pytest.mark.db


def test_health_ok_with_real_db(migrated_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(db, "get_engine", lambda: migrated_engine)
    monkeypatch.setattr("api.main.get_engine", lambda: migrated_engine)
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": "ok"}


def test_health_reports_db_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    broken = create_engine(
        "postgresql+psycopg://nobody:nope@127.0.0.1:1/none", connect_args={"connect_timeout": 1}
    )
    monkeypatch.setattr("api.main.get_engine", lambda: broken)
    with TestClient(app) as client:
        r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "degraded", "db": "error"}
