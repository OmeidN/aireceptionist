"""Every stub satisfies its interface and the registry selects by name/env."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
from core.interfaces import LLM, STT, TTS, Calendar, Message, Slot, Telephony
from core.providers import ProviderRegistry, UnknownProviderError, stubs


@pytest.mark.parametrize(
    ("interface", "stub"),
    [
        (Telephony, stubs.StubTelephony),
        (STT, stubs.StubSTT),
        (LLM, stubs.StubLLM),
        (TTS, stubs.StubTTS),
        (Calendar, stubs.StubCalendar),
    ],
)
def test_stub_implements_every_abstract_method(interface: type, stub: type) -> None:
    assert issubclass(stub, interface)
    instance = stub()  # would raise TypeError if any abstract method were missing
    for name in getattr(interface, "__abstractmethods__", set()):
        assert callable(getattr(instance, name))
        # Signatures must match the interface (same parameter names) so adapters are swappable.
        want = list(inspect.signature(getattr(interface, name)).parameters)
        got = list(inspect.signature(getattr(stub, name)).parameters)
        assert got == want, f"{stub.__name__}.{name} signature differs from {interface.__name__}"


def test_registry_defaults_to_stub(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "TELEPHONY_PROVIDER",
        "STT_PROVIDER",
        "LLM_PROVIDER",
        "TTS_PROVIDER",
        "CALENDAR_PROVIDER",
    ):
        monkeypatch.delenv(var, raising=False)
    assert isinstance(ProviderRegistry.telephony.get(), stubs.StubTelephony)
    assert isinstance(ProviderRegistry.stt.get(), stubs.StubSTT)
    assert isinstance(ProviderRegistry.llm.get(), stubs.StubLLM)
    assert isinstance(ProviderRegistry.tts.get(), stubs.StubTTS)
    assert isinstance(ProviderRegistry.calendar.get(), stubs.StubCalendar)


def test_registry_reads_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STT_PROVIDER", "stub")
    assert isinstance(ProviderRegistry.stt.get(), stubs.StubSTT)


def test_registry_unknown_name_fails_loudly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "does-not-exist")
    with pytest.raises(UnknownProviderError, match="does-not-exist.*LLM_PROVIDER.*stub"):
        ProviderRegistry.llm.get()


def test_registry_register_custom() -> None:
    class MyTTS(stubs.StubTTS):
        pass

    ProviderRegistry.tts.register("mine", MyTTS)
    try:
        assert isinstance(ProviderRegistry.tts.get("mine"), MyTTS)
        assert "mine" in ProviderRegistry.tts.names()
    finally:
        ProviderRegistry.tts._factories.pop("mine")


async def _chunks(*items: bytes) -> AsyncIterator[bytes]:
    for item in items:
        yield item


def test_stub_stt_yields_final_transcripts() -> None:
    async def go() -> list[str]:
        stt = stubs.StubSTT()
        out = [
            t
            async for t in stt.stream(_chunks(b"ab", b"abcd"), sample_rate=8000, keywords=["Trane"])
        ]
        assert all(t.is_final for t in out)
        assert stt.last_keywords == ["Trane"]
        return [t.text for t in out]

    assert asyncio.run(go()) == ["stub transcript (2 bytes)", "stub transcript (4 bytes)"]


def test_stub_llm_streams_text_then_usage() -> None:
    async def go() -> tuple[str, dict[str, int] | None]:
        llm = stubs.StubLLM()
        text, usage = "", None
        async for chunk in llm.complete([Message("user", "hello")], model="stub-model"):
            if chunk.text:
                text += chunk.text
            if chunk.usage is not None:
                usage = dict(chunk.usage)
        return text, usage

    text, usage = asyncio.run(go())
    assert text == stubs.StubLLM.reply
    assert usage is not None and usage["output_tokens"] > 0


def test_stub_tts_is_deterministic() -> None:
    async def render() -> bytes:
        tts = stubs.StubTTS()
        return b"".join([c async for c in tts.synthesize("Hello", voice_id="v1", sample_rate=8000)])

    a, b = asyncio.run(render()), asyncio.run(render())
    assert a == b and len(a) > 0


def test_stub_calendar_slots_booking_idempotency_and_conflict() -> None:
    async def go() -> None:
        cal = stubs.StubCalendar()
        start = datetime(2026, 10, 1, 8, tzinfo=UTC)
        slots = await cal.free_slots(
            window_start=start, window_end=start + timedelta(hours=4), duration_minutes=60
        )
        assert len(slots) == 4

        first = await cal.book(slots[0], summary="s", description="d", idempotency_key="k1")
        again = await cal.book(slots[0], summary="s", description="d", idempotency_key="k1")
        assert first.status == "booked" and again.event_id == first.event_id
        assert len(cal.events) == 1

        conflict = await cal.book(slots[0], summary="s", description="d", idempotency_key="k2")
        assert conflict.status == "slot_taken"

        remaining = await cal.free_slots(
            window_start=start, window_end=start + timedelta(hours=4), duration_minutes=60
        )
        assert len(remaining) == 3

        assert first.event_id is not None
        await cal.cancel(first.event_id)
        assert await cal.is_free(slots[0])

    asyncio.run(go())


def test_slot_requires_tz_aware_and_ordered() -> None:
    naive = datetime(2026, 10, 1, 8)
    with pytest.raises(ValueError, match="timezone-aware"):
        Slot(naive, naive + timedelta(hours=1))
    aware = datetime(2026, 10, 1, 8, tzinfo=UTC)
    with pytest.raises(ValueError, match="after start"):
        Slot(aware, aware)


def test_stub_telephony_records_side_effects() -> None:
    async def go() -> None:
        tel = stubs.StubTelephony()
        assert tel.validate_webhook("https://x", {}, "stub-valid")
        assert not tel.validate_webhook("https://x", {}, "forged")
        call = tel.parse_inbound_call(
            {"CallSid": "CA1", "From": "+15551112222", "To": "+15553334444"}
        )
        assert call.to_number == "+15553334444"
        assert 'url="wss://agent/ws"' in tel.inbound_call_response(call, "wss://agent/ws")
        await tel.send_sms("+15551112222", "hi")
        await tel.transfer("CA1", "+15559990000")
        await tel.hangup("CA1")
        assert tel.sent_sms == [("+15551112222", "hi")]
        assert tel.transfers == [("CA1", "+15559990000")]
        assert tel.hangups == ["CA1"]

    asyncio.run(go())
