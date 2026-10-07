import pytest
from agent.latency import TurnLatency, percentile, summarize
from agent.pricing import CallUsage, estimate_cost


def test_percentile_single_and_span() -> None:
    assert percentile([10.0], 50) == 10.0
    assert percentile([0.0, 10.0], 50) == 5.0
    # 4 points, p95 lands near the top.
    assert percentile([0, 10, 20, 30], 95) == pytest.approx(28.5)


def test_percentile_rejects_empty() -> None:
    with pytest.raises(ValueError, match="empty"):
        percentile([], 50)


def test_summarize_empty_and_one_turn() -> None:
    assert summarize([]) == {"turns": [], "p50_ms": None, "p95_ms": None}
    stats = summarize([TurnLatency(stt_ms=100, llm_ttft_ms=80, tts_ttfb_ms=40, total_ms=220)])
    assert stats["p50_ms"] == 220
    assert stats["p95_ms"] == 220
    turns = stats["turns"]
    assert isinstance(turns, list)
    assert set(turns[0]) == {"stt_ms", "llm_ttft_ms", "tts_ttfb_ms", "total_ms"}


def test_cost_matches_hand_calculation() -> None:
    prices = {
        "twilio_usd_per_minute": 0.0085,
        "deepgram_usd_per_minute": 0.0077,
        "llm_input_usd_per_million": 0.40,
        "llm_cached_input_usd_per_million": 0.10,
        "llm_output_usd_per_million": 1.60,
        "cartesia_usd_per_character": 0.00003,
    }
    usage = CallUsage(
        twilio_seconds=60,
        deepgram_seconds=60,
        llm_input_tokens=1_000_000,
        llm_cached_input_tokens=250_000,
        llm_output_tokens=1_000_000,
        cartesia_characters=1000,
    )
    cost = estimate_cost(usage, prices)
    # 750k uncached input * 0.40 + 250k cached * 0.10 + 1M output * 1.60
    assert cost["twilio_usd"] == pytest.approx(0.0085)
    assert cost["deepgram_usd"] == pytest.approx(0.0077)
    assert cost["llm_usd"] == pytest.approx(0.30 + 0.025 + 1.60)
    assert cost["tts_usd"] == pytest.approx(0.03)
    assert cost["per_minute_usd"] == pytest.approx(cost["total_usd"])


def test_cached_tokens_are_not_billed_twice() -> None:
    prices = {
        "twilio_usd_per_minute": 0,
        "deepgram_usd_per_minute": 0,
        "llm_input_usd_per_million": 1.0,
        "llm_cached_input_usd_per_million": 0.0,
        "llm_output_usd_per_million": 0.0,
        "cartesia_usd_per_character": 0.0,
    }
    cost = estimate_cost(CallUsage(llm_input_tokens=100, llm_cached_input_tokens=100), prices)
    assert cost["llm_usd"] == 0
