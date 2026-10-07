"""Twilio Media Streams JSON messages, shared by the server, the simulator, and tests."""

from __future__ import annotations

import base64
import json
import struct
import wave
from pathlib import Path


def start_message(
    *,
    stream_sid: str = "MZ_SIM",
    call_sid: str = "CA_SIM",
    from_number: str = "+15551110000",
    to_number: str = "+15555550100",
) -> str:
    return json.dumps(
        {
            "event": "start",
            "start": {
                "streamSid": stream_sid,
                "callSid": call_sid,
                "customParameters": {"from": from_number, "to": to_number},
                "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
            },
        }
    )


def media_message(stream_sid: str, payload: bytes) -> str:
    return json.dumps(
        {
            "event": "media",
            "streamSid": stream_sid,
            "media": {"payload": base64.b64encode(payload).decode("ascii")},
        }
    )


def stop_message(stream_sid: str) -> str:
    return json.dumps({"event": "stop", "streamSid": stream_sid})


def write_tone_wav(path: Path, *, seconds: float = 0.4, rate: int = 8000) -> None:
    """Mono 16-bit tone. 8 kHz matches Twilio so the simulator does not resample."""
    count = int(rate * seconds)
    samples = [8000 if (i // 40) % 2 == 0 else -8000 for i in range(count)]
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(struct.pack(f"<{count}h", *samples))


def wav_to_mulaw(path: Path) -> bytes:
    from agent.audio import pcm16_to_mulaw

    with wave.open(str(path), "rb") as handle:
        if handle.getnchannels() != 1 or handle.getsampwidth() != 2:
            raise ValueError("WAV must be mono 16-bit")
        if handle.getframerate() != 8000:
            raise ValueError("WAV must be 8000 Hz (Twilio Media Streams rate)")
        pcm = handle.readframes(handle.getnframes())
    return pcm16_to_mulaw(pcm)
