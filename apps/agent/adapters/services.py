"""Build the Pipecat services for a live call.

Pipecat already owns the streaming clients (barge-in, mulaw, partial transcripts).
These factories are the only place those SDKs are constructed. `packages/core`
stays free of provider imports. The pull-style STT/LLM/TTS interfaces remain for
non-realtime callers; a phone call uses this module.
"""

from __future__ import annotations

import os
from collections.abc import Sequence
from typing import Any

# Nova-3 keyword boosting uses `keyterm`. Empty until a tenant vocabulary exists (M2).
DEFAULT_KEYTERMS: tuple[str, ...] = (
    "HVAC",
    "furnace",
    "heat pump",
    "thermostat",
    "capacitor",
    "condenser",
)

DEFAULT_VOICE_ID = "71a7ad14-091c-4e8e-a314-022ece01c121"
DEFAULT_LLM_MODEL = "gpt-4.1-mini"


def build_deepgram_stt(keyterms: Sequence[str] = DEFAULT_KEYTERMS) -> Any:
    from pipecat.services.deepgram.stt import DeepgramSTTService

    return DeepgramSTTService(
        api_key=_required("DEEPGRAM_API_KEY"),
        settings=DeepgramSTTService.Settings(
            model="nova-3",
            language="en",
            interim_results=True,
            smart_format=True,
            punctuate=True,
            keyterm=list(keyterms),
        ),
    )


def build_openai_llm() -> Any:
    from pipecat.services.openai.llm import OpenAILLMService

    # The system prompt is the first context message (stable prefix) so OpenAI
    # prompt caching can hit once the prompt is long enough. No extra flag.
    return OpenAILLMService(
        api_key=_required("LLM_API_KEY"),
        model=os.environ.get("LLM_MODEL", "").strip() or DEFAULT_LLM_MODEL,
    )


def build_cartesia_tts() -> Any:
    from pipecat.services.cartesia.tts import CartesiaTTSService

    voice = os.environ.get("CARTESIA_DEFAULT_VOICE_ID", "").strip() or DEFAULT_VOICE_ID
    return CartesiaTTSService(
        api_key=_required("CARTESIA_API_KEY"),
        settings=CartesiaTTSService.Settings(voice=voice),
    )


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"{name} is not set")
    return value
