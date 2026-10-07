"""Turn provider usage into a dollar estimate. Unit prices live in pricing.json."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

_PRICES_PATH = Path(__file__).with_name("pricing.json")


@dataclass(frozen=True)
class CallUsage:
    twilio_seconds: float = 0
    deepgram_seconds: float = 0
    llm_input_tokens: int = 0
    llm_cached_input_tokens: int = 0
    llm_output_tokens: int = 0
    cartesia_characters: int = 0


@lru_cache
def load_prices() -> dict[str, float]:
    raw = json.loads(_PRICES_PATH.read_text(encoding="utf-8"))
    return {key: float(value) for key, value in raw.items() if isinstance(value, int | float)}


def estimate_cost(usage: CallUsage, prices: dict[str, float] | None = None) -> dict[str, float]:
    """Return a breakdown in USD. Cached prompt tokens are billed at the cached rate, not both."""
    table = prices if prices is not None else load_prices()
    uncached_input = max(usage.llm_input_tokens - usage.llm_cached_input_tokens, 0)
    twilio = usage.twilio_seconds / 60 * table["twilio_usd_per_minute"]
    deepgram = usage.deepgram_seconds / 60 * table["deepgram_usd_per_minute"]
    llm = (
        uncached_input * table["llm_input_usd_per_million"]
        + usage.llm_cached_input_tokens * table["llm_cached_input_usd_per_million"]
        + usage.llm_output_tokens * table["llm_output_usd_per_million"]
    ) / 1_000_000
    tts = usage.cartesia_characters * table["cartesia_usd_per_character"]
    total = twilio + deepgram + llm + tts
    minutes = usage.twilio_seconds / 60 if usage.twilio_seconds else 0
    return {
        "twilio_usd": round(twilio, 6),
        "deepgram_usd": round(deepgram, 6),
        "llm_usd": round(llm, 6),
        "tts_usd": round(tts, 6),
        "total_usd": round(total, 6),
        "per_minute_usd": round(total / minutes, 6) if minutes else 0.0,
        "twilio_seconds": usage.twilio_seconds,
        "deepgram_seconds": usage.deepgram_seconds,
        "llm_input_tokens": float(usage.llm_input_tokens),
        "llm_cached_input_tokens": float(usage.llm_cached_input_tokens),
        "llm_output_tokens": float(usage.llm_output_tokens),
        "cartesia_characters": float(usage.cartesia_characters),
    }
