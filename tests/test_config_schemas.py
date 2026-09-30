from decimal import Decimal
from typing import Any

import pytest
from core.config import (
    KNOWN_TOOLS,
    BusinessHours,
    EmergencyRules,
    ServiceArea,
    TenantConfig,
    UrgentAction,
)
from pydantic import ValidationError

VALID_CONFIG: dict[str, Any] = {
    "services": [
        {"name": "AC Repair", "duration_minutes": 90, "description": "Diagnose and repair"},
        {"name": "Furnace Tune-Up", "duration_minutes": 60},
    ],
    "service_call_fee": "89.00",
    "faqs": [{"question": "Do you service Trane?", "answer": "Yes, all major brands."}],
    "policies": {"cancellation": "24 hours notice"},
    "vocabulary": ["Trane", "Carrier", "heat pump", "Trane"],
    "emergency_rules": {
        "during_hours": "book_earliest_and_flag",
        "after_hours": "transfer_on_call",
        "on_call_number": "+16025550100",
    },
    "enabled_tools": ["save_lead", "book_appointment", "check_availability"],
}


def test_valid_config_parses_and_normalizes() -> None:
    cfg = TenantConfig.model_validate(VALID_CONFIG)
    assert cfg.service_call_fee == Decimal("89.00")
    assert cfg.vocabulary == ["Trane", "Carrier", "heat pump"]  # deduped, order kept
    assert cfg.enabled_tools == ["book_appointment", "check_availability", "save_lead"]
    assert cfg.emergency_rules.after_hours is UrgentAction.TRANSFER_ON_CALL


def test_defaults_enable_all_known_tools() -> None:
    cfg = TenantConfig.model_validate({"services": [{"name": "x", "duration_minutes": 30}]})
    assert set(cfg.enabled_tools) == KNOWN_TOOLS
    assert cfg.faqs == [] and cfg.policies == {} and cfg.vocabulary == []


@pytest.mark.parametrize(
    ("patch", "message"),
    [
        ({"services": []}, "at least 1 item"),
        ({"services": [{"name": "A", "duration_minutes": 5}]}, "greater than or equal to 15"),
        (
            {
                "services": [
                    {"name": "AC", "duration_minutes": 30},
                    {"name": "ac", "duration_minutes": 30},
                ]
            },
            "unique",
        ),
        ({"service_call_fee": "-1"}, "greater than or equal to 0"),
        ({"enabled_tools": ["save_lead", "launch_rocket"]}, "unknown tools"),
        ({"emergency_rules": {"after_hours": "transfer_on_call"}}, "on_call_number is required"),
        ({"emergency_rules": {"after_hours": "call_the_president"}}, "Input should be"),
        ({"unexpected_field": 1}, "Extra inputs are not permitted"),
        ({"faqs": [{"question": "", "answer": "x"}]}, "at least 1 character"),
    ],
)
def test_invalid_configs_rejected(patch: dict[str, Any], message: str) -> None:
    data = {**VALID_CONFIG, **patch}
    with pytest.raises(ValidationError) as exc:
        TenantConfig.model_validate(data)
    assert message in str(exc.value)


def test_emergency_rules_defaults() -> None:
    rules = EmergencyRules()
    assert rules.during_hours is UrgentAction.BOOK_EARLIEST_AND_FLAG
    assert rules.after_hours is UrgentAction.TAKE_MESSAGE
    assert rules.no_heat_urgent_below_f == 40


class TestBusinessHours:
    def test_weekday_schedule(self) -> None:
        bh = BusinessHours.model_validate(
            {
                "days": {
                    "mon": {"open": "07:00", "close": "18:00"},
                    "sat": {"open": "08:00", "close": "12:00"},
                }
            }
        )
        assert set(bh.days) == {"mon", "sat"}
        assert bh.days["mon"].open.hour == 7

    def test_always_open_needs_no_days(self) -> None:
        assert BusinessHours.model_validate({"always_open": True}).days == {}

    def test_empty_schedule_rejected(self) -> None:
        with pytest.raises(ValidationError, match="at least one open day"):
            BusinessHours.model_validate({})

    def test_open_equals_close_rejected(self) -> None:
        with pytest.raises(ValidationError, match="must differ"):
            BusinessHours.model_validate({"days": {"mon": {"open": "09:00", "close": "09:00"}}})

    def test_overnight_hours_allowed(self) -> None:
        bh = BusinessHours.model_validate({"days": {"fri": {"open": "22:00", "close": "02:00"}}})
        assert bh.days["fri"].close.hour == 2

    def test_unknown_day_rejected(self) -> None:
        with pytest.raises(ValidationError):
            BusinessHours.model_validate({"days": {"funday": {"open": "09:00", "close": "17:00"}}})


class TestServiceArea:
    def test_zip_list_sorted_and_deduped(self) -> None:
        sa = ServiceArea.model_validate({"zip_codes": ["85032", "85001", "85032"]})
        assert sa.zip_codes == ["85001", "85032"]

    def test_radius_mode(self) -> None:
        sa = ServiceArea.model_validate({"center_zip": "85001", "radius_miles": 25})
        assert sa.radius_miles == 25

    @pytest.mark.parametrize(
        ("data", "message"),
        [
            ({}, "needs zip_codes or center_zip"),
            ({"zip_codes": ["8500"]}, "invalid ZIP codes"),
            ({"zip_codes": ["ABCDE"]}, "invalid ZIP codes"),
            ({"center_zip": "85001"}, "must be set together"),
            ({"radius_miles": 10}, "must be set together"),
            ({"center_zip": "85001", "radius_miles": 0}, "greater than 0"),
            ({"center_zip": "850", "radius_miles": 10}, "5 digits"),
        ],
    )
    def test_invalid(self, data: dict[str, Any], message: str) -> None:
        with pytest.raises(ValidationError) as exc:
            ServiceArea.model_validate(data)
        assert message in str(exc.value)
