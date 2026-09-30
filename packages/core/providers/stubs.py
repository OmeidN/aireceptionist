"""Deterministic stub implementations of every provider interface.

Used for local development without API keys, and in CI. Each stub returns fixed,
predictable data so tests can assert on it.
"""

from __future__ import annotations

import hashlib
from collections.abc import AsyncIterator, Mapping, Sequence
from datetime import datetime, timedelta

from core.interfaces import (
    LLM,
    STT,
    TTS,
    BookingResult,
    Calendar,
    InboundCall,
    LLMChunk,
    Message,
    Slot,
    Telephony,
    ToolSpec,
    Transcript,
)


class StubTelephony(Telephony):
    def __init__(self) -> None:
        self.sent_sms: list[tuple[str, str]] = []
        self.transfers: list[tuple[str, str]] = []
        self.hangups: list[str] = []

    def validate_webhook(self, url: str, params: Mapping[str, str], signature: str) -> bool:
        return signature == "stub-valid"

    def parse_inbound_call(self, params: Mapping[str, str]) -> InboundCall:
        return InboundCall(
            provider_call_id=params.get("CallSid", "stub-call"),
            from_number=params.get("From", "+15550000000"),
            to_number=params.get("To", "+15550000001"),
        )

    def inbound_call_response(self, call: InboundCall, stream_url: str) -> str:
        return f'<Response><Connect><Stream url="{stream_url}"/></Connect></Response>'

    async def transfer(self, provider_call_id: str, to_number: str) -> None:
        self.transfers.append((provider_call_id, to_number))

    async def hangup(self, provider_call_id: str) -> None:
        self.hangups.append(provider_call_id)

    async def send_sms(self, to_number: str, body: str) -> str:
        self.sent_sms.append((to_number, body))
        return f"stub-sms-{len(self.sent_sms)}"


class StubSTT(STT):
    """Emits one final transcript per audio chunk, echoing the chunk length."""

    async def stream(
        self,
        audio: AsyncIterator[bytes],
        *,
        sample_rate: int,
        keywords: Sequence[str] = (),
    ) -> AsyncIterator[Transcript]:
        self.last_keywords = list(keywords)
        async for chunk in audio:
            yield Transcript(
                text=f"stub transcript ({len(chunk)} bytes)", is_final=True, confidence=0.99
            )


class StubLLM(LLM):
    """Streams a canned reply word by word. Never calls tools."""

    reply = "This is a stub response from the receptionist."

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] = (),
        temperature: float = 0.3,
    ) -> AsyncIterator[LLMChunk]:
        words = self.reply.split(" ")
        for i, word in enumerate(words):
            sep = "" if i == len(words) - 1 else " "
            yield LLMChunk(text=word + sep)
        prompt_chars = sum(len(m.content) for m in messages)
        yield LLMChunk(usage={"input_tokens": prompt_chars // 4, "output_tokens": len(words)})


class StubTTS(TTS):
    """Yields deterministic pseudo-audio derived from the text (not real speech)."""

    async def synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        sample_rate: int,
    ) -> AsyncIterator[bytes]:
        digest = hashlib.sha256(f"{voice_id}:{text}".encode()).digest()
        # ~20 ms of 16-bit mono per chunk, 3 chunks.
        chunk_len = int(sample_rate * 0.02) * 2
        for i in range(3):
            yield (digest * (chunk_len // len(digest) + 1))[:chunk_len] if i < 2 else digest


class StubCalendar(Calendar):
    """In-memory calendar. Slots are hourly within the window; bookings are remembered."""

    def __init__(self) -> None:
        self.events: dict[str, Slot] = {}  # event_id -> slot
        self._by_key: dict[str, str] = {}  # idempotency_key -> event_id

    async def free_slots(
        self,
        *,
        window_start: datetime,
        window_end: datetime,
        duration_minutes: int,
    ) -> list[Slot]:
        slots: list[Slot] = []
        cursor = window_start.replace(minute=0, second=0, microsecond=0)
        step = timedelta(minutes=duration_minutes)
        while cursor + step <= window_end:
            slot = Slot(cursor, cursor + step)
            if await self.is_free(slot):
                slots.append(slot)
            cursor += step
        return slots

    async def is_free(self, slot: Slot) -> bool:
        return all(not (s.start < slot.end and slot.start < s.end) for s in self.events.values())

    async def book(
        self,
        slot: Slot,
        *,
        summary: str,
        description: str,
        idempotency_key: str,
    ) -> BookingResult:
        if idempotency_key in self._by_key:
            return BookingResult(status="booked", event_id=self._by_key[idempotency_key])
        if not await self.is_free(slot):
            return BookingResult(status="slot_taken")
        event_id = f"stub-evt-{len(self.events) + 1}"
        self.events[event_id] = slot
        self._by_key[idempotency_key] = event_id
        return BookingResult(status="booked", event_id=event_id)

    async def cancel(self, event_id: str) -> None:
        self.events.pop(event_id, None)
