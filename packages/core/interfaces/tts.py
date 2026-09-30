"""Text-to-speech interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class TTS(ABC):
    """Streaming text-to-speech.

    Implementations: CartesiaTTS (M1), CachedTTS wrapper (M6). Output is raw PCM
    bytes at sample_rate Hz; the pipeline resamples for the carrier if needed.
    """

    @abstractmethod
    def synthesize(
        self,
        text: str,
        *,
        voice_id: str,
        sample_rate: int,
    ) -> AsyncIterator[bytes]:
        """Yield audio chunks for text as they are produced."""
