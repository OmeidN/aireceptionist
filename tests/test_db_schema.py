"""Migrations apply cleanly and produce the schema in plan section 6."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from api.models import Base, Booking, Call, Lead, Tenant, TenantConfigRow
from sqlalchemy import Engine, inspect, select
from sqlalchemy.orm import Session

from tests.conftest import run_alembic

EXPECTED_COLUMNS: dict[str, set[str]] = {
    "tenants": {
        "id", "name", "timezone", "phone_number", "transfer_number", "business_hours",
        "after_hours_policy", "voice_id", "llm_model", "persona_name", "greeting_text",
        "service_area", "created_at", "updated_at",
    },
    "tenant_config": {
        "tenant_id", "services", "service_call_fee", "faqs", "policies", "vocabulary",
        "emergency_rules", "enabled_tools", "updated_at",
    },
    "integrations": {
        "id", "tenant_id", "type", "encrypted_credentials", "settings", "created_at", "updated_at",
    },
    "calls": {
        "id", "tenant_id", "from_number", "started_at", "ended_at", "duration_sec", "outcome",
        "transcript", "summary", "recording_url", "cost_breakdown", "latency_stats",
    },
    "leads": {
        "id", "tenant_id", "call_id", "name", "phone", "address", "issue_description",
        "system_type", "urgency", "preferred_time", "status", "created_at", "updated_at",
    },
    "bookings": {
        "id", "tenant_id", "lead_id", "calendar_event_id", "start_time", "end_time", "status",
        "created_at", "updated_at",
    },
}  # fmt: skip

pytestmark = pytest.mark.db


def test_all_tables_and_columns_exist(migrated_engine: Engine) -> None:
    insp = inspect(migrated_engine)
    tables = set(insp.get_table_names())
    assert set(EXPECTED_COLUMNS) <= tables, f"missing tables: {set(EXPECTED_COLUMNS) - tables}"
    for table, expected in EXPECTED_COLUMNS.items():
        actual = {c["name"] for c in insp.get_columns(table)}
        assert actual == expected, (
            f"{table}: missing {expected - actual}, extra {actual - expected}"
        )


def test_indexes_and_uniques(migrated_engine: Engine) -> None:
    insp = inspect(migrated_engine)
    tenant_uniques = {tuple(u["column_names"]) for u in insp.get_unique_constraints("tenants")}
    assert ("phone_number",) in tenant_uniques
    for table, index in [
        ("calls", "ix_calls_tenant_started"),
        ("leads", "ix_leads_tenant_created"),
        ("bookings", "ix_bookings_tenant_start"),
        ("integrations", "ix_integrations_tenant_type"),
    ]:
        assert index in {i["name"] for i in insp.get_indexes(table)}, f"{table} lacks {index}"


def test_orm_models_match_migrated_schema(migrated_engine: Engine) -> None:
    """The ORM metadata must describe the same tables/columns the migration created."""
    insp = inspect(migrated_engine)
    for table in Base.metadata.sorted_tables:
        db_cols = {c["name"] for c in insp.get_columns(table.name)}
        assert {c.name for c in table.columns} == db_cols, table.name


def test_downgrade_and_upgrade_are_clean(db_url: str, migrated_engine: Engine) -> None:
    down = run_alembic("downgrade", "base", db_url=db_url)
    assert down.returncode == 0, down.stderr
    assert set(inspect(migrated_engine).get_table_names()) <= {"alembic_version"}
    up = run_alembic("upgrade", "head", db_url=db_url)
    assert up.returncode == 0, up.stderr
    assert set(EXPECTED_COLUMNS) <= set(inspect(migrated_engine).get_table_names())


def test_insert_full_graph_and_cascade(migrated_engine: Engine) -> None:
    with Session(migrated_engine) as s:
        tenant = Tenant(
            name="Test HVAC",
            timezone="America/Phoenix",
            phone_number=f"+1602555{uuid.uuid4().int % 10000:04d}",
            business_hours={"always_open": True},
            after_hours_policy="take_message",
            persona_name="Sam",
            greeting_text="Hi, this is Sam, an AI assistant for Test HVAC.",
            service_area={"zip_codes": ["85001"]},
        )
        tenant.config = TenantConfigRow(
            services=[{"name": "AC Repair", "duration_minutes": 90}],
            faqs=[], policies={}, vocabulary=[], emergency_rules={}, enabled_tools=[],
        )  # fmt: skip
        s.add(tenant)
        s.flush()
        call = Call(tenant_id=tenant.id, from_number="+16025550199", started_at=datetime.now(UTC))
        s.add(call)
        s.flush()
        lead = Lead(tenant_id=tenant.id, call_id=call.id, name="Pat", phone="+16025550199")
        s.add(lead)
        s.flush()
        s.add(
            Booking(
                tenant_id=tenant.id,
                lead_id=lead.id,
                calendar_event_id="evt-1",
                start_time=datetime(2026, 10, 2, 15, tzinfo=UTC),
                end_time=datetime(2026, 10, 2, 16, 30, tzinfo=UTC),
            )
        )
        s.commit()
        tenant_id = tenant.id

        assert s.scalar(select(Booking).where(Booking.tenant_id == tenant_id)) is not None
        s.delete(s.get(Tenant, tenant_id))
        s.commit()
        for model in (TenantConfigRow, Call, Lead, Booking):
            assert s.scalar(select(model).where(model.tenant_id == tenant_id)) is None
