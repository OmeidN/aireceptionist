"""Play a WAV into the agent websocket using Twilio's media-stream message format.

Example:
    uv run python scripts/simulate_call.py --url ws://localhost:8001/ws
    uv run python scripts/simulate_call.py --url ws://localhost:8001/ws --wav caller.wav

The WAV must be mono, 16-bit, 8000 Hz. With no --wav, a short tone is generated.
Requires the agent to be running. Stub providers are enough for a round trip.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import tempfile
from pathlib import Path
from typing import Any

from agent.twilio_messages import (
    media_message,
    start_message,
    stop_message,
    wav_to_mulaw,
    write_tone_wav,
)

_STREAM = "MZ_SIM"
_FRAME = 160


async def _read_burst(ws: Any, first_timeout: float = 3.0) -> bytes:
    """Read media frames until a short gap. Returns the raw mu-law payload."""
    chunks: list[bytes] = []
    while True:
        timeout = 0.4 if chunks else first_timeout
        try:
            raw = await asyncio.wait_for(ws.recv(), timeout)
        except TimeoutError:
            if chunks:
                return b"".join(chunks)
            raise
        if isinstance(raw, bytes):
            continue
        message = json.loads(raw)
        if message.get("event") == "media":
            chunks.append(base64.b64decode(message["media"]["payload"]))


async def exchange(url: str, wav_path: Path) -> dict[str, int]:
    import websockets

    mulaw = wav_to_mulaw(wav_path)
    async with websockets.connect(url) as ws:
        await ws.send(start_message(stream_sid=_STREAM))
        greeting = await _read_burst(ws)
        for offset in range(0, len(mulaw), _FRAME):
            await ws.send(media_message(_STREAM, mulaw[offset : offset + _FRAME]))
        reply = await _read_burst(ws)
        await ws.send(stop_message(_STREAM))
    if not greeting:
        raise RuntimeError("no greeting audio")
    if not reply:
        raise RuntimeError("no reply audio")
    return {"greeting_bytes": len(greeting), "reply_bytes": len(reply)}


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulate a Twilio call against the agent")
    parser.add_argument("--url", default="ws://localhost:8001/ws")
    parser.add_argument("--wav", type=Path, default=None)
    args = parser.parse_args()
    if args.wav is None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tone.wav"
            write_tone_wav(path)
            result = asyncio.run(exchange(args.url, path))
    else:
        result = asyncio.run(exchange(args.url, args.wav))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
