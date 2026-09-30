"""initial schema: tenants, tenant_config, integrations, calls, leads, bookings

Revision ID: 0001
Revises:
Create Date: 2026-09-30
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _uuid_pk() -> sa.Column[Any]:
    return sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True)


def _tenant_fk(nullable: bool = False) -> sa.Column[Any]:
    return sa.Column(
        "tenant_id",
        postgresql.UUID(as_uuid=True),
        sa.ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=nullable,
    )


def _ts(name: str, *, nullable: bool = False, default_now: bool = False) -> sa.Column[Any]:
    return sa.Column(
        name,
        sa.DateTime(timezone=True),
        nullable=nullable,
        server_default=sa.func.now() if default_now else None,
    )


def upgrade() -> None:
    op.create_table(
        "tenants",
        _uuid_pk(),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("phone_number", sa.String(20), nullable=False),
        sa.Column("transfer_number", sa.String(20)),
        sa.Column("business_hours", postgresql.JSONB, nullable=False),
        sa.Column("after_hours_policy", sa.String(32), nullable=False),
        sa.Column("voice_id", sa.String(120)),
        sa.Column("llm_model", sa.String(120)),
        sa.Column("persona_name", sa.String(60), nullable=False),
        sa.Column("greeting_text", sa.Text, nullable=False),
        sa.Column("service_area", postgresql.JSONB, nullable=False),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
        sa.UniqueConstraint("phone_number", name="uq_tenants_phone_number"),
    )

    op.create_table(
        "tenant_config",
        sa.Column(
            "tenant_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("tenants.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("services", postgresql.JSONB, nullable=False),
        sa.Column("service_call_fee", sa.Numeric(8, 2)),
        sa.Column("faqs", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("policies", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("vocabulary", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("emergency_rules", postgresql.JSONB, nullable=False, server_default="{}"),
        sa.Column("enabled_tools", postgresql.JSONB, nullable=False, server_default="[]"),
        _ts("updated_at", default_now=True),
    )

    op.create_table(
        "integrations",
        _uuid_pk(),
        _tenant_fk(),
        sa.Column("type", sa.String(40), nullable=False),
        sa.Column("encrypted_credentials", sa.Text, nullable=False),
        sa.Column("settings", postgresql.JSONB, nullable=False, server_default="{}"),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
    )
    op.create_index(
        "ix_integrations_tenant_type", "integrations", ["tenant_id", "type"], unique=True
    )

    op.create_table(
        "calls",
        _uuid_pk(),
        _tenant_fk(),
        sa.Column("from_number", sa.String(20), nullable=False),
        _ts("started_at"),
        _ts("ended_at", nullable=True),
        sa.Column("duration_sec", sa.Integer),
        sa.Column("outcome", sa.String(20)),
        sa.Column("transcript", postgresql.JSONB),
        sa.Column("summary", sa.Text),
        sa.Column("recording_url", sa.Text),
        sa.Column("cost_breakdown", postgresql.JSONB),
        sa.Column("latency_stats", postgresql.JSONB),
    )
    op.create_index("ix_calls_tenant_started", "calls", ["tenant_id", "started_at"])

    op.create_table(
        "leads",
        _uuid_pk(),
        _tenant_fk(),
        sa.Column(
            "call_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("calls.id", ondelete="SET NULL"),
        ),
        sa.Column("name", sa.String(120)),
        sa.Column("phone", sa.String(20)),
        sa.Column("address", sa.Text),
        sa.Column("issue_description", sa.Text),
        sa.Column("system_type", sa.String(40)),
        sa.Column("urgency", sa.String(20)),
        sa.Column("preferred_time", sa.String(120)),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
    )
    op.create_index("ix_leads_tenant_created", "leads", ["tenant_id", "created_at"])

    op.create_table(
        "bookings",
        _uuid_pk(),
        _tenant_fk(),
        sa.Column(
            "lead_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("leads.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("calendar_event_id", sa.String(255), nullable=False),
        _ts("start_time"),
        _ts("end_time"),
        sa.Column("status", sa.String(20), nullable=False, server_default="confirmed"),
        _ts("created_at", default_now=True),
        _ts("updated_at", default_now=True),
    )
    op.create_index("ix_bookings_tenant_start", "bookings", ["tenant_id", "start_time"])


def downgrade() -> None:
    op.drop_table("bookings")
    op.drop_table("leads")
    op.drop_table("calls")
    op.drop_table("integrations")
    op.drop_table("tenant_config")
    op.drop_table("tenants")
