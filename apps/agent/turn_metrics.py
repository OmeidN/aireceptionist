"""Turn a Pipecat frame stream into the latency and usage records we store."""

from __future__ import annotations

import time

from pipecat.frames.frames import (
    MetricsFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.metrics.metrics import (
    LLMUsageMetricsData,
    STTUsageMetricsData,
    TTFBMetricsData,
    TTSUsageMetricsData,
)

from agent.latency import TurnLatency
from agent.pricing import CallUsage


class TurnAccumulator:
    """Watch frames in order. One TurnLatency is emitted per caller pause that gets a reply."""

    def __init__(self) -> None:
        self.turns: list[TurnLatency] = []
        self.user_lines: list[str] = []
        self.usage = CallUsage()
        self._eos: float | None = None
        self._stt_ms: float | None = None
        self._llm_ms: float | None = None
        self._tts_ms: float | None = None
        self._closed = False

    def observe(self, frame: object) -> None:
        if isinstance(frame, UserStoppedSpeakingFrame):
            self._eos = time.perf_counter()
            self._stt_ms = self._llm_ms = self._tts_ms = None
            self._closed = False
            return
        if isinstance(frame, TranscriptionFrame):
            self.user_lines.append(frame.text)
            if self._eos is not None and self._stt_ms is None:
                self._stt_ms = (time.perf_counter() - self._eos) * 1000
            return
        if isinstance(frame, MetricsFrame):
            self._note_metrics(frame)
            return
        if isinstance(frame, TTSAudioRawFrame) and self._eos is not None and not self._closed:
            total_ms = (time.perf_counter() - self._eos) * 1000
            self.turns.append(
                TurnLatency(
                    stt_ms=round(self._stt_ms or 0, 1),
                    llm_ttft_ms=round(self._llm_ms or 0, 1),
                    tts_ttfb_ms=round(self._tts_ms or 0, 1),
                    total_ms=round(total_ms, 1),
                )
            )
            self._closed = True

    def _note_metrics(self, frame: MetricsFrame) -> None:
        for item in frame.data:
            processor = item.processor.lower()
            if isinstance(item, TTFBMetricsData):
                millis = item.value * 1000
                if "llm" in processor or "openai" in processor:
                    self._llm_ms = millis
                elif "tts" in processor or "cartesia" in processor:
                    self._tts_ms = millis
                elif "stt" in processor or "deepgram" in processor:
                    self._stt_ms = millis
            elif isinstance(item, LLMUsageMetricsData):
                tokens = item.value
                self.usage = CallUsage(
                    twilio_seconds=self.usage.twilio_seconds,
                    deepgram_seconds=self.usage.deepgram_seconds,
                    llm_input_tokens=self.usage.llm_input_tokens + tokens.prompt_tokens,
                    llm_cached_input_tokens=self.usage.llm_cached_input_tokens
                    + (tokens.cache_read_input_tokens or 0),
                    llm_output_tokens=self.usage.llm_output_tokens + tokens.completion_tokens,
                    cartesia_characters=self.usage.cartesia_characters,
                )
            elif isinstance(item, STTUsageMetricsData):
                self.usage = CallUsage(
                    twilio_seconds=self.usage.twilio_seconds,
                    deepgram_seconds=self.usage.deepgram_seconds + item.value.audio_seconds,
                    llm_input_tokens=self.usage.llm_input_tokens,
                    llm_cached_input_tokens=self.usage.llm_cached_input_tokens,
                    llm_output_tokens=self.usage.llm_output_tokens,
                    cartesia_characters=self.usage.cartesia_characters,
                )
            elif isinstance(item, TTSUsageMetricsData):
                self.usage = CallUsage(
                    twilio_seconds=self.usage.twilio_seconds,
                    deepgram_seconds=self.usage.deepgram_seconds,
                    llm_input_tokens=self.usage.llm_input_tokens,
                    llm_cached_input_tokens=self.usage.llm_cached_input_tokens,
                    llm_output_tokens=self.usage.llm_output_tokens,
                    cartesia_characters=self.usage.cartesia_characters + item.value,
                )
