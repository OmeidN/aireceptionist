"""The single tenant used until M2 looks tenants up by the dialed number."""

from __future__ import annotations

import os
from uuid import UUID

HARDCODED_TENANT_ID = UUID("11111111-1111-4111-8111-111111111111")
BUSINESS_NAME = "Summit HVAC"
PERSONA_NAME = "Alex"
DEFAULT_PHONE = "+15555550100"
GREETING = "Thanks for calling Summit HVAC. I'm Alex, an AI assistant."


def records_calls() -> bool:
    return os.environ.get("RECORDS_CALLS", "").strip().lower() in {"1", "true", "yes"}


def inbound_phone() -> str:
    return os.environ.get("TWILIO_PHONE_NUMBER", "").strip() or DEFAULT_PHONE
