import struct

from agent.audio import linear_to_mulaw, mulaw_to_linear, mulaw_to_pcm16, pcm16_to_mulaw


def test_silence_byte() -> None:
    assert linear_to_mulaw(0) == 0xFF


def test_round_trip_is_close() -> None:
    for sample in (0, 100, -100, 1000, -1000, 8000, -16000, 32000):
        decoded = mulaw_to_linear(linear_to_mulaw(sample))
        assert abs(decoded - sample) <= max(32, abs(sample) // 16)


def test_pcm_buffer_round_trip() -> None:
    pcm = struct.pack("<4h", 0, 500, -500, 2000)
    back = mulaw_to_pcm16(pcm16_to_mulaw(pcm))
    samples = struct.unpack("<4h", back)
    assert samples[0] == 0
    assert abs(samples[1] - 500) < 40
    assert abs(samples[2] + 500) < 40
