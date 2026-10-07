import pytest
from agent.turn_metrics import TurnAccumulator
from pipecat.frames.frames import (
    MetricsFrame,
    TranscriptionFrame,
    TTSAudioRawFrame,
    UserStoppedSpeakingFrame,
)
from pipecat.metrics.metrics import TTFBMetricsData


def test_one_pause_produces_one_turn_with_all_four_latencies() -> None:
    acc = TurnAccumulator()
    acc.observe(UserStoppedSpeakingFrame())
    acc.observe(TranscriptionFrame(text="the ac is out", user_id="caller", timestamp="t"))
    acc.observe(
        MetricsFrame(
            data=[
                TTFBMetricsData(processor="OpenAILLMService#0", model="gpt-4.1-mini", value=0.2),
                TTFBMetricsData(processor="CartesiaTTSService#0", model="sonic", value=0.05),
            ]
        )
    )
    audio = TTSAudioRawFrame(audio=b"\x00\x00", sample_rate=8000, num_channels=1)
    acc.observe(audio)
    acc.observe(audio)  # more audio in the same reply must not open a second turn
    assert len(acc.turns) == 1
    turn = acc.turns[0]
    assert turn.llm_ttft_ms == pytest.approx(200)
    assert turn.tts_ttfb_ms == pytest.approx(50)
    assert turn.stt_ms >= 0
    assert turn.total_ms >= 0
    assert acc.user_lines == ["the ac is out"]
