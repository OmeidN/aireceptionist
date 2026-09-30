"""LLM interface with streaming and function calling."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

Role = Literal["system", "user", "assistant", "tool"]


@dataclass(frozen=True)
class Message:
    role: Role
    content: str
    # For role == "tool": the id of the tool call this message answers.
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ToolSpec:
    """A function the model may call. parameters is a JSON Schema object."""

    name: str
    description: str
    parameters: Mapping[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: Mapping[str, Any]


@dataclass(frozen=True)
class LLMChunk:
    """One streamed piece of a completion.

    Exactly one of text / tool_call is set per chunk. usage is populated only on the
    final chunk, when the provider reports it (input/output/cached token counts).
    """

    text: str | None = None
    tool_call: ToolCall | None = None
    usage: Mapping[str, int] | None = None


class LLM(ABC):
    """Streaming chat completion behind a provider-neutral API.

    Implementations must support a per-call model override so tenants can pick
    their model, and should enable prompt caching when the provider supports it.
    """

    @abstractmethod
    def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        tools: Sequence[ToolSpec] = (),
        temperature: float = 0.3,
    ) -> AsyncIterator[LLMChunk]:
        """Stream a completion for the conversation."""
