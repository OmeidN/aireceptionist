"""FastAPI application entry point."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import JSONResponse

import api.event_loop  # noqa: F401  # selector loop before any connection on Windows
from api import db
from api.settings import get_settings

app = FastAPI(title="AI Receptionist API", version="0.0.1")


@app.get("/health")
async def health() -> JSONResponse:
    """Liveness + a real database ping."""
    db_ok = await db.ping(db.get_engine())
    body = {"status": "ok" if db_ok else "degraded", "db": "ok" if db_ok else "error"}
    return JSONResponse(body, status_code=200 if db_ok else 503)


def run() -> None:
    import uvicorn

    uvicorn.run("api.main:app", host="0.0.0.0", port=get_settings().api_port)  # noqa: S104


if __name__ == "__main__":
    run()
