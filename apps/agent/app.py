"""Agent service: Twilio webhook, media-stream websocket, health check."""

from __future__ import annotations

import os

import api.event_loop  # noqa: F401  # selector loop before any connection on Windows
from core.interfaces import Telephony
from core.providers import ProviderRegistry
from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.responses import Response

from agent.adapters.telephony.twilio import TwilioTelephony
from agent.hardcoded_tenant import inbound_phone
from agent.stub_session import StubCallSession

app = FastAPI(title="AI Receptionist Agent", version="0.0.1")


def _twilio_from_env() -> TwilioTelephony:
    return TwilioTelephony(
        account_sid=os.environ.get("TWILIO_ACCOUNT_SID", ""),
        auth_token=os.environ.get("TWILIO_AUTH_TOKEN", ""),
        from_number=inbound_phone(),
    )


ProviderRegistry.telephony.register("twilio", _twilio_from_env)


def use_stub_pipeline() -> bool:
    """The Pipecat path runs only when STT, LLM, and TTS are all real providers."""
    return any(
        os.environ.get(name, "stub") == "stub"
        for name in ("STT_PROVIDER", "LLM_PROVIDER", "TTS_PROVIDER")
    )


def _external_url(request: Request) -> str:
    base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/")
    if base:
        return f"{base}{request.url.path}"
    return str(request.url)


def _stream_url(request: Request) -> str:
    base = os.environ.get("PUBLIC_BASE_URL", "").rstrip("/") or str(request.base_url).rstrip("/")
    ws_base = base.replace("https://", "wss://").replace("http://", "ws://")
    return f"{ws_base}/ws"


def _telephony() -> Telephony:
    return ProviderRegistry.telephony.get()


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/twilio/voice")
async def inbound_voice(request: Request) -> Response:
    form = await request.form()
    params = {key: str(value) for key, value in form.items()}
    signature = request.headers.get("X-Twilio-Signature", "")
    telephony = _telephony()
    if not telephony.validate_webhook(_external_url(request), params, signature):
        raise HTTPException(status_code=403, detail="invalid signature")
    call = telephony.parse_inbound_call(params)
    body = telephony.inbound_call_response(call, _stream_url(request))
    return Response(content=body, media_type="application/xml")


@app.websocket("/ws")
async def media_stream(websocket: WebSocket) -> None:
    await websocket.accept()
    if use_stub_pipeline():
        await StubCallSession(websocket).run()
        return
    from agent.pipeline import run_pipecat_session

    await run_pipecat_session(websocket)
