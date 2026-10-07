"""Twilio adapter: webhook signature, TwiML <Connect><Stream>, SMS, transfer, hangup."""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
from xml.sax.saxutils import escape

from core.interfaces import InboundCall, Telephony


class TwilioTelephony(Telephony):
    def __init__(self, account_sid: str, auth_token: str, from_number: str = "") -> None:
        self._account_sid = account_sid
        self._auth_token = auth_token
        self._from_number = from_number

    def validate_webhook(self, url: str, params: Mapping[str, str], signature: str) -> bool:
        if not self._auth_token or not signature:
            return False
        from twilio.request_validator import RequestValidator

        return bool(RequestValidator(self._auth_token).validate(url, dict(params), signature))

    def parse_inbound_call(self, params: Mapping[str, str]) -> InboundCall:
        return InboundCall(
            provider_call_id=params.get("CallSid", ""),
            from_number=params.get("From", ""),
            to_number=params.get("To", ""),
        )

    def inbound_call_response(self, call: InboundCall, stream_url: str) -> str:
        url = escape(stream_url, {'"': "&quot;"})
        caller = escape(call.from_number)
        dialed = escape(call.to_number)
        return (
            '<?xml version="1.0" encoding="UTF-8"?>'
            "<Response><Connect><Stream"
            f' url="{url}">'
            f'<Parameter name="from" value="{caller}" />'
            f'<Parameter name="to" value="{dialed}" />'
            "</Stream></Connect></Response>"
        )

    async def send_sms(self, to_number: str, body: str) -> str:
        def _send() -> str:
            from twilio.rest import Client

            message = Client(self._account_sid, self._auth_token).messages.create(
                to=to_number, from_=self._from_number, body=body
            )
            sid = message.sid
            return str(sid) if sid else ""

        return await asyncio.to_thread(_send)

    async def transfer(self, provider_call_id: str, to_number: str) -> None:
        twiml = f"<Response><Dial>{escape(to_number)}</Dial></Response>"
        await self._update_call(provider_call_id, twiml)

    async def hangup(self, provider_call_id: str) -> None:
        await self._update_call(provider_call_id, "<Response><Hangup/></Response>")

    async def _update_call(self, provider_call_id: str, twiml: str) -> None:
        def _update() -> None:
            from twilio.rest import Client

            Client(self._account_sid, self._auth_token).calls(provider_call_id).update(twiml=twiml)

        await asyncio.to_thread(_update)
