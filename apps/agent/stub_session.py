"""Twilio-websocket call using the stub providers. This is the CI path (no API keys)."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import struct
import time
from datetime import UTC, datetime

from core.providers.stubs import StubLLM
from fastapi import WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from agent.audio import pcm16_to_mulaw
from agent.greeting import with_disclosure
from agent.hardcoded_tenant import BUSINESS_NAME, GREETING, PERSONA_NAME, records_calls
from agent.latency import TurnLatency, summarize
from agent.persistence import save_call
from agent.pricing import CallUsage, estimate_cost
from agent.prompt import system_prompt

log = logging.getLogger("agent.stub")

# How long a gap in inbound audio means the caller paused.
_END_OF_UTTERANCE_SEC = 0.15
_SILENCE_PROMPT_SEC = 5.0
_FRAME = 160  # 20 ms of 8 kHz mu-law
_STUB_USER_TEXT = "My air conditioner is not cooling."


def _tone(text: str) -> bytes:
    """Deterministic PCM so the same phrase always sounds the same on the stub path."""
    count = 1600  # 200 ms at 8 kHz
    flip = 20 + (len(text) % 30)
    samples = [6000 if (i // flip) % 2 == 0 else -6000 for i in range(count)]
    return struct.pack(f"<{count}h", *samples)


class StubCallSession:
    def __init__(self, websocket: WebSocket) -> None:
        self._ws = websocket
        self.stream_sid = ""
        self.from_number = "+10000000000"
        self.transcript: list[dict[str, str]] = []
        self.turns: list[TurnLatency] = []
        self.inbound = bytearray()
        self._utterance = bytearray()
        self._utterance_started: float | None = None
        self._responded = False
        self._idle: asyncio.Task[None] | None = None
        self._silence: asyncio.Task[None] | None = None
        self._started_at = datetime.now(UTC)
        self._started_mono = time.monotonic()
        self._saved = False
        self.greeting = with_disclosure(GREETING, records_calls=records_calls())
        # Touch the prompt so a misconfigured build fails at session start, not mid-call.
        self._system = system_prompt(business_name=BUSINESS_NAME, persona_name=PERSONA_NAME)

    async def run(self) -> None:
        try:
            while True:
                message = json.loads(await self._ws.receive_text())
                await self._on_message(message)
        except WebSocketDisconnect:
            log.info("caller disconnected")
        except Exception:
            log.exception("call failed")
            try:
                await self._speak("Sorry, something went wrong. Please call back.")
            except Exception:
                log.exception("could not play the failure message")
        finally:
            await self._cancel_timers()
            await self._finish()

    async def _on_message(self, message: dict[str, object]) -> None:
        event = message.get("event")
        if event == "start":
            await self._on_start(message)
        elif event == "media" and self.stream_sid:
            await self._on_media(message)
        elif event == "stop":
            await self._finish()
            raise WebSocketDisconnect

    async def _on_start(self, message: dict[str, object]) -> None:
        start = message.get("start")
        if not isinstance(start, dict):
            return
        self.stream_sid = str(start.get("streamSid", ""))
        params = start.get("customParameters")
        if isinstance(params, dict) and params.get("from"):
            self.from_number = str(params["from"])
        await self._speak(self.greeting)
        self.transcript.append({"role": "assistant", "text": self.greeting})
        self._silence = asyncio.create_task(self._prompt_if_silent())

    async def _on_media(self, message: dict[str, object]) -> None:
        media = message.get("media")
        if not isinstance(media, dict):
            return
        payload = media.get("payload")
        if not isinstance(payload, str):
            return
        chunk = base64.b64decode(payload)
        self.inbound.extend(chunk)
        if self._utterance_started is None:
            self._utterance_started = time.perf_counter()
        self._utterance.extend(chunk)
        if self._silence is not None:
            self._silence.cancel()
            self._silence = None
        if self._idle is not None:
            self._idle.cancel()
        self._idle = asyncio.create_task(self._respond_after_pause())

    async def _respond_after_pause(self) -> None:
        try:
            await asyncio.sleep(_END_OF_UTTERANCE_SEC)
        except asyncio.CancelledError:
            return
        if self._responded or not self._utterance or self._utterance_started is None:
            return
        self._responded = True
        end_of_speech = time.perf_counter()
        stt_ms = (end_of_speech - self._utterance_started) * 1000
        self.transcript.append({"role": "user", "text": _STUB_USER_TEXT})
        llm_started = time.perf_counter()
        reply = StubLLM.reply
        llm_ttft_ms = (time.perf_counter() - llm_started) * 1000
        tts_started = time.perf_counter()
        audio = pcm16_to_mulaw(_tone(reply))
        tts_ttfb_ms = (time.perf_counter() - tts_started) * 1000
        await self._send_mulaw(audio)
        total_ms = (time.perf_counter() - end_of_speech) * 1000
        turn = TurnLatency(
            stt_ms=round(stt_ms, 1),
            llm_ttft_ms=round(llm_ttft_ms, 1),
            tts_ttfb_ms=round(tts_ttfb_ms, 1),
            total_ms=round(total_ms, 1),
        )
        self.turns.append(turn)
        self.transcript.append({"role": "assistant", "text": reply})
        logging.getLogger("agent.latency").info(
            json.dumps({"event": "turn_latency", "stream_sid": self.stream_sid, **turn.__dict__})
        )

    async def _prompt_if_silent(self) -> None:
        try:
            await asyncio.sleep(_SILENCE_PROMPT_SEC)
        except asyncio.CancelledError:
            return
        if self._utterance:
            return
        prompt = (
            f"Are you still there? This is {PERSONA_NAME}, an AI assistant for {BUSINESS_NAME}."
        )
        await self._speak(prompt)
        self.transcript.append({"role": "assistant", "text": prompt})

    async def _speak(self, text: str) -> None:
        await self._send_mulaw(pcm16_to_mulaw(_tone(text)))

    async def _send_mulaw(self, audio: bytes) -> None:
        if self._ws.client_state != WebSocketState.CONNECTED:
            return
        payload = audio or (b"\xff" * _FRAME)
        for offset in range(0, len(payload), _FRAME):
            frame = payload[offset : offset + _FRAME]
            await self._ws.send_text(
                json.dumps(
                    {
                        "event": "media",
                        "streamSid": self.stream_sid,
                        "media": {"payload": base64.b64encode(frame).decode("ascii")},
                    }
                )
            )

    async def _cancel_timers(self) -> None:
        for task in (self._idle, self._silence):
            if task is not None:
                task.cancel()
        await asyncio.sleep(0)  # let cancellations land before we close the socket

    async def _finish(self) -> None:
        if self._saved:
            return
        self._saved = True
        ended = datetime.now(UTC)
        duration = max(int(time.monotonic() - self._started_mono), 0)
        heard_caller = any(turn["role"] == "user" for turn in self.transcript)
        outcome = "completed" if heard_caller else "abandoned"
        usage = CallUsage(
            twilio_seconds=float(duration),
            deepgram_seconds=len(self.inbound) / 8000,
            llm_input_tokens=len(self._system) // 4,
            llm_output_tokens=len(StubLLM.reply.split()),
            cartesia_characters=sum(len(item["text"]) for item in self.transcript),
        )
        saved = False
        try:
            await save_call(
                from_number=self.from_number,
                started_at=self._started_at,
                ended_at=ended,
                duration_sec=duration,
                outcome=outcome,
                transcript=self.transcript,
                latency_stats=summarize(self.turns),
                cost_breakdown=estimate_cost(usage),
            )
            saved = True
        except Exception:
            log.exception("failed to save call")
        if self._ws.client_state == WebSocketState.CONNECTED:
            await self._ws.send_text(json.dumps({"event": "call_saved", "ok": saved}))
