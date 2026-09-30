"""Select provider implementations by name (from environment variables).

Real adapters (Twilio, Deepgram, ...) are registered by the app that owns them, e.g.
`ProviderRegistry.register_stt("deepgram", DeepgramSTT)`, so this package never
imports a provider SDK. Unknown names fail loudly; there is no silent fallback.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from typing import Generic, TypeVar

from core.interfaces import LLM, STT, TTS, Calendar, Telephony
from core.providers import stubs

T = TypeVar("T")


class UnknownProviderError(LookupError):
    pass


class _Slot(Generic[T]):
    def __init__(self, kind: str, env_var: str) -> None:
        self.kind = kind
        self.env_var = env_var
        self._factories: dict[str, Callable[[], T]] = {}

    def register(self, name: str, factory: Callable[[], T]) -> None:
        self._factories[name] = factory

    def names(self) -> list[str]:
        return sorted(self._factories)

    def get(self, name: str | None = None) -> T:
        chosen = name or os.environ.get(self.env_var, "stub")
        try:
            return self._factories[chosen]()
        except KeyError:
            raise UnknownProviderError(
                f"Unknown {self.kind} provider '{chosen}' (from {self.env_var}). "
                f"Known: {', '.join(self.names())}"
            ) from None


class ProviderRegistry:
    telephony: _Slot[Telephony] = _Slot("telephony", "TELEPHONY_PROVIDER")
    stt: _Slot[STT] = _Slot("stt", "STT_PROVIDER")
    llm: _Slot[LLM] = _Slot("llm", "LLM_PROVIDER")
    tts: _Slot[TTS] = _Slot("tts", "TTS_PROVIDER")
    calendar: _Slot[Calendar] = _Slot("calendar", "CALENDAR_PROVIDER")


ProviderRegistry.telephony.register("stub", stubs.StubTelephony)
ProviderRegistry.stt.register("stub", stubs.StubSTT)
ProviderRegistry.llm.register("stub", stubs.StubLLM)
ProviderRegistry.tts.register("stub", stubs.StubTTS)
ProviderRegistry.calendar.register("stub", stubs.StubCalendar)
