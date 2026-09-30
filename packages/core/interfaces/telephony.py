"""Telephony interface: inbound call handling, transfer, hangup, transactional SMS."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class InboundCall:
    """Normalized description of an inbound call, independent of the carrier."""

    provider_call_id: str
    from_number: str  # E.164
    to_number: str  # E.164 (the tenant's inbound number)


class Telephony(ABC):
    """Carrier-agnostic call control.

    Implementations: TwilioTelephony (M1), later Telnyx. The websocket media stream
    itself is handled by the agent pipeline transport; this interface covers the
    HTTP webhook side and out-of-band call control.
    """

    @abstractmethod
    def validate_webhook(self, url: str, params: Mapping[str, str], signature: str) -> bool:
        """Return True if the inbound webhook request is authentic."""

    @abstractmethod
    def parse_inbound_call(self, params: Mapping[str, str]) -> InboundCall:
        """Turn the carrier's webhook payload into an InboundCall."""

    @abstractmethod
    def inbound_call_response(self, call: InboundCall, stream_url: str) -> str:
        """Return the carrier-specific response body that connects the call to stream_url."""

    @abstractmethod
    async def transfer(self, provider_call_id: str, to_number: str) -> None:
        """Transfer the live call to a human at to_number."""

    @abstractmethod
    async def hangup(self, provider_call_id: str) -> None:
        """End the call."""

    @abstractmethod
    async def send_sms(self, to_number: str, body: str) -> str:
        """Send a transactional SMS. Returns the provider message id."""
