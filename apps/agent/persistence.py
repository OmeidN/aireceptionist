"""Write the hardcoded tenant (if needed) and the call row."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from api.db import get_sessionmaker
from api.models import Call, Tenant

from agent.hardcoded_tenant import (
    BUSINESS_NAME,
    GREETING,
    HARDCODED_TENANT_ID,
    PERSONA_NAME,
    inbound_phone,
)

log = logging.getLogger("agent.calls")


async def ensure_hardcoded_tenant() -> UUID:
    async with get_sessionmaker()() as session:
        existing = await session.get(Tenant, HARDCODED_TENANT_ID)
        if existing is None:
            session.add(
                Tenant(
                    id=HARDCODED_TENANT_ID,
                    name=BUSINESS_NAME,
                    timezone="America/Phoenix",
                    phone_number=inbound_phone(),
                    business_hours={"always_open": True},
                    after_hours_policy="take_message",
                    persona_name=PERSONA_NAME,
                    greeting_text=GREETING,
                    service_area={"zip_codes": ["85001"]},
                )
            )
            await session.commit()
        return HARDCODED_TENANT_ID


async def save_call(
    *,
    from_number: str,
    started_at: datetime,
    ended_at: datetime,
    duration_sec: int,
    outcome: str,
    transcript: list[dict[str, Any]],
    latency_stats: dict[str, Any],
    cost_breakdown: dict[str, Any],
) -> UUID:
    tenant_id = await ensure_hardcoded_tenant()
    async with get_sessionmaker()() as session:
        call = Call(
            tenant_id=tenant_id,
            from_number=from_number,
            started_at=started_at,
            ended_at=ended_at,
            duration_sec=duration_sec,
            outcome=outcome,
            transcript=transcript,
            latency_stats=latency_stats,
            cost_breakdown=cost_breakdown,
        )
        session.add(call)
        await session.commit()
        log.info("saved call %s outcome=%s", call.id, outcome)
        return call.id


def utcnow() -> datetime:
    return datetime.now(UTC)
