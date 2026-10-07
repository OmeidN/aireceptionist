"""Greeting text. The spoken greeting always discloses that the caller is talking to an AI."""

from __future__ import annotations

AI_DISCLOSURE = "This is an AI assistant."
RECORDING_DISCLOSURE = "This call may be recorded."


def with_disclosure(greeting: str, *, records_calls: bool) -> str:
    text = greeting.strip()
    if "ai assistant" not in text.lower():
        text = f"{text} {AI_DISCLOSURE}"
    if records_calls and "recorded" not in text.lower():
        text = f"{text} {RECORDING_DISCLOSURE}"
    return text
