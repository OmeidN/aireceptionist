"""Per-turn latency math. Pure functions so tests do not need a live call."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class TurnLatency:
    """Milliseconds. total_ms is caller-stopped-speaking to first audio byte sent."""

    stt_ms: float
    llm_ttft_ms: float
    tts_ttfb_ms: float
    total_ms: float


def percentile(values: list[float], p: float) -> float:
    """Linear-interpolation percentile. p is 0-100."""
    if not values:
        raise ValueError("percentile of an empty list")
    if not 0 <= p <= 100:
        raise ValueError("p must be between 0 and 100")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (len(ordered) - 1) * (p / 100)
    low = math.floor(rank)
    high = math.ceil(rank)
    if low == high:
        return ordered[low]
    weight = rank - low
    return ordered[low] * (1 - weight) + ordered[high] * weight


def summarize(turns: list[TurnLatency]) -> dict[str, object]:
    """Shape stored on calls.latency_stats. Empty input still returns the keys."""
    totals = [turn.total_ms for turn in turns]
    return {
        "turns": [asdict(turn) for turn in turns],
        "p50_ms": round(percentile(totals, 50), 1) if totals else None,
        "p95_ms": round(percentile(totals, 95), 1) if totals else None,
    }
