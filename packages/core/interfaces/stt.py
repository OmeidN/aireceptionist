"""Speech-to-text interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Transcript:
    """A transcript segment.

    is_final is False for interim (may change) results and True once the provider
    commits the segment. confidence is 0..1 when available, else None.
    """

    text: str
    is_final: bool
    confidence: float | None = None


class STT(ABC):
    """Streaming speech-to-text.

    Implementations: DeepgramSTT (M1). Audio is raw PCM bytes; sample_rate is in Hz.
    keywords are boosted terms (tenant vocabulary, M2).
    """

    @abstractmethod
    def stream(
        self,
        audio: AsyncIterator[bytes],
        *,
        sample_rate: int,
        keywords: Sequence[str] = (),
    ) -> AsyncIterator[Transcript]:
        """Consume audio chunks and yield transcripts as they become available."""
