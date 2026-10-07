"""Round trip on the Twilio websocket with stub providers, and a calls row at the end."""

from __future__ import annotations

import json
import logging

import api.db as db
import pytest
from agent.app import app
from agent.twilio_messages import media_message, start_message, stop_message
from api.models import Call
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.orm import Session

pytestmark = pytest.mark.db

_STREAM = "MZ_TEST"


def _read_media(ws: object, count: int) -> bytes:
    chunks: list[bytes] = []
    import base64

    while len(b"".join(chunks)) < count:
        raw = ws.receive_text()  # type: ignore[attr-defined]
        message = json.loads(raw)
        if message.get("event") == "media":
            chunks.append(base64.b64decode(message["media"]["payload"]))
    return b"".join(chunks)


def test_stub_call_round_trip(
    db_url: str,
    migrated_engine: object,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    from sqlalchemy.engine import Engine

    assert isinstance(migrated_engine, Engine)
    for name in ("STT_PROVIDER", "LLM_PROVIDER", "TTS_PROVIDER"):
        monkeypatch.setenv(name, "stub")
    engine = create_async_engine(db_url)
    monkeypatch.setattr(db, "get_engine", lambda: engine)
    caplog.set_level(logging.INFO, logger="agent.latency")
    try:
        with TestClient(app) as client:
            with client.websocket_connect("/ws") as ws:
                ws.send_text(start_message(stream_sid=_STREAM, from_number="+15551110000"))
                greeting = _read_media(ws, 1600)
                ws.send_text(media_message(_STREAM, b"\xff" * 160))
                reply = _read_media(ws, 1600)
                ws.send_text(stop_message(_STREAM))
                saved = json.loads(ws.receive_text())
        assert greeting and reply
        assert saved == {"event": "call_saved", "ok": True}
        with Session(migrated_engine) as session:
            call = session.scalars(select(Call).where(Call.from_number == "+15551110000")).one()
        assert call.outcome == "completed"
        assert call.duration_sec is not None
        transcript = call.transcript or []
        assert any(item["role"] == "user" for item in transcript)
        assert any("AI assistant" in item["text"] for item in transcript)
        stats = call.latency_stats or {}
        assert stats["p50_ms"] is not None
        turn = stats["turns"][0]
        assert {"stt_ms", "llm_ttft_ms", "tts_ttfb_ms", "total_ms"} <= set(turn)
        cost = call.cost_breakdown or {}
        assert "total_usd" in cost and "per_minute_usd" in cost
        latency_logs = [rec.getMessage() for rec in caplog.records if rec.name == "agent.latency"]
        assert latency_logs
        payload = json.loads(latency_logs[0])
        assert {"stt_ms", "llm_ttft_ms", "tts_ttfb_ms", "total_ms"} <= set(payload)
    finally:
        import asyncio

        asyncio.run(engine.dispose())
