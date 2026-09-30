"""Tenant configuration schemas.

These validate the JSON stored in `tenants.business_hours`, `tenants.service_area`,
and every JSON column of `tenant_config`. Validation lives here, in code, so the
LLM is never the thing deciding whether a config value is acceptable.
"""

from __future__ import annotations

import re
from datetime import time
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# Tools the agent may be granted (plan section 8). enabled_tools must be a subset.
KNOWN_TOOLS: frozenset[str] = frozenset(
    {
        "check_availability",
        "book_appointment",
        "save_lead",
        "lookup_existing_appointment",
        "transfer_to_human",
        "send_sms",
        "trigger_emergency_protocol",
    }
)

_ZIP_RE = re.compile(r"^\d{5}$")

Weekday = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS: tuple[Weekday, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class DayHours(_Strict):
    """Open/close for one day. Hours that span midnight (e.g. 22:00-02:00) are allowed."""

    open: time
    close: time

    @model_validator(mode="after")
    def _not_equal(self) -> DayHours:
        if self.open == self.close:
            raise ValueError("open and close must differ (omit the day to mark it closed)")
        return self


class BusinessHours(_Strict):
    """Weekly schedule. A missing day means closed. `always_open` overrides everything."""

    always_open: bool = False
    days: dict[Weekday, DayHours] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _some_hours(self) -> BusinessHours:
        if not self.always_open and not self.days:
            raise ValueError("business_hours must list at least one open day or set always_open")
        return self


class AfterHoursPolicy(StrEnum):
    TAKE_MESSAGE = "take_message"
    TRANSFER_ON_CALL = "transfer_on_call"
    BOOK_NEXT_AVAILABLE = "book_next_available"


class ServiceArea(_Strict):
    """Either an explicit ZIP list or a radius around a center ZIP (never both empty)."""

    zip_codes: list[str] = Field(default_factory=list)
    center_zip: str | None = None
    radius_miles: Annotated[float, Field(gt=0, le=200)] | None = None

    @field_validator("zip_codes")
    @classmethod
    def _zips(cls, v: list[str]) -> list[str]:
        bad = [z for z in v if not _ZIP_RE.match(z)]
        if bad:
            raise ValueError(f"invalid ZIP codes: {bad}")
        return sorted(set(v))

    @field_validator("center_zip")
    @classmethod
    def _center(cls, v: str | None) -> str | None:
        if v is not None and not _ZIP_RE.match(v):
            raise ValueError("center_zip must be 5 digits")
        return v

    @model_validator(mode="after")
    def _one_mode(self) -> ServiceArea:
        radius_mode = self.center_zip is not None or self.radius_miles is not None
        if radius_mode and (self.center_zip is None or self.radius_miles is None):
            raise ValueError("center_zip and radius_miles must be set together")
        if not self.zip_codes and not radius_mode:
            raise ValueError("service_area needs zip_codes or center_zip + radius_miles")
        return self


class Service(_Strict):
    name: Annotated[str, Field(min_length=1, max_length=80)]
    duration_minutes: Annotated[int, Field(ge=15, le=480)]
    description: Annotated[str, Field(max_length=300)] = ""


class Faq(_Strict):
    question: Annotated[str, Field(min_length=1, max_length=300)]
    answer: Annotated[str, Field(min_length=1, max_length=1000)]


class UrgentAction(StrEnum):
    TRANSFER_ON_CALL = "transfer_on_call"
    BOOK_EARLIEST_AND_FLAG = "book_earliest_and_flag"
    TAKE_MESSAGE = "take_message"


class EmergencyRules(_Strict):
    """Tenant policy for urgent-but-not-life-threatening cases (plan section 7).

    Life-safety cases (gas, CO, fire) are hardcoded in the HVAC vertical and are not
    configurable here on purpose.
    """

    during_hours: UrgentAction = UrgentAction.BOOK_EARLIEST_AND_FLAG
    after_hours: UrgentAction = UrgentAction.TAKE_MESSAGE
    on_call_number: str | None = None
    # Below this outdoor temperature (F), "no heat" is treated as urgent.
    no_heat_urgent_below_f: Annotated[int, Field(ge=-40, le=80)] = 40
    # Above this outdoor temperature (F), "no AC" with vulnerable occupants is urgent.
    no_ac_urgent_above_f: Annotated[int, Field(ge=50, le=130)] = 90

    @model_validator(mode="after")
    def _on_call_required(self) -> EmergencyRules:
        needs = UrgentAction.TRANSFER_ON_CALL in (self.during_hours, self.after_hours)
        if needs and not self.on_call_number:
            raise ValueError("on_call_number is required when transfer_on_call is used")
        return self


class TenantConfig(_Strict):
    """Everything in the tenant_config table, validated."""

    services: Annotated[list[Service], Field(min_length=1)]
    service_call_fee: Annotated[Decimal, Field(ge=0, max_digits=8, decimal_places=2)] | None = None
    faqs: list[Faq] = Field(default_factory=list)
    policies: dict[str, str] = Field(default_factory=dict)
    vocabulary: list[Annotated[str, Field(min_length=1, max_length=50)]] = Field(
        default_factory=list
    )
    emergency_rules: EmergencyRules = Field(default_factory=EmergencyRules)
    enabled_tools: list[str] = Field(default_factory=lambda: sorted(KNOWN_TOOLS))

    @field_validator("services")
    @classmethod
    def _unique_services(cls, v: list[Service]) -> list[Service]:
        names = [s.name.lower() for s in v]
        if len(names) != len(set(names)):
            raise ValueError("service names must be unique")
        return v

    @field_validator("vocabulary")
    @classmethod
    def _dedupe_vocab(cls, v: list[str]) -> list[str]:
        seen: dict[str, None] = {}
        for term in v:
            seen.setdefault(term, None)
        return list(seen)

    @field_validator("enabled_tools")
    @classmethod
    def _known_tools(cls, v: list[str]) -> list[str]:
        unknown = sorted(set(v) - KNOWN_TOOLS)
        if unknown:
            raise ValueError(f"unknown tools: {unknown}. Known: {sorted(KNOWN_TOOLS)}")
        return sorted(set(v))
