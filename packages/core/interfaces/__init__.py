"""Provider interfaces. Keep these small and free of provider-specific types."""

from core.interfaces.calendar import BookingResult, Calendar, Slot
from core.interfaces.llm import LLM, LLMChunk, Message, ToolCall, ToolSpec
from core.interfaces.stt import STT, Transcript
from core.interfaces.telephony import InboundCall, Telephony
from core.interfaces.tts import TTS

__all__ = [
    "LLM",
    "STT",
    "TTS",
    "BookingResult",
    "Calendar",
    "InboundCall",
    "LLMChunk",
    "Message",
    "Slot",
    "Telephony",
    "ToolCall",
    "ToolSpec",
    "Transcript",
]
