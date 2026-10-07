"""G.711 mu-law conversion for Twilio Media Streams (8 kHz, 8-bit PCMU).

Pipecat's Twilio serializer also converts audio. This module is the one our tests
and the stub pipeline own, so the conversion does not depend on a provider SDK.
"""

from __future__ import annotations

import struct

_BIAS = 0x84
_CLIP = 32635


def linear_to_mulaw(sample: int) -> int:
    """Encode one 16-bit PCM sample as a mu-law byte."""
    if sample < 0:
        sign = 0x80
        sample = -sample
    else:
        sign = 0
    if sample > _CLIP:
        sample = _CLIP
    sample += _BIAS
    exponent = 7
    mask = 0x4000
    while exponent > 0 and (sample & mask) == 0:
        exponent -= 1
        mask >>= 1
    mantissa = (sample >> (exponent + 3)) & 0x0F
    return ~(sign | (exponent << 4) | mantissa) & 0xFF


def mulaw_to_linear(byte: int) -> int:
    """Decode one mu-law byte to a 16-bit PCM sample."""
    byte = ~byte & 0xFF
    sign = byte & 0x80
    exponent = (byte >> 4) & 0x07
    mantissa = byte & 0x0F
    sample = ((mantissa << 3) + _BIAS) << exponent
    sample -= _BIAS
    return -sample if sign else sample


def pcm16_to_mulaw(pcm: bytes) -> bytes:
    """Little-endian 16-bit PCM to mu-law bytes. A trailing odd byte is ignored."""
    count = len(pcm) // 2
    samples = struct.unpack(f"<{count}h", pcm[: count * 2])
    return bytes(linear_to_mulaw(sample) for sample in samples)


def mulaw_to_pcm16(data: bytes) -> bytes:
    """Mu-law bytes to little-endian 16-bit PCM."""
    return struct.pack(f"<{len(data)}h", *(mulaw_to_linear(byte) for byte in data))
