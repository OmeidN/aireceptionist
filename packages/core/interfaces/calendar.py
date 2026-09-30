"""Calendar interface for availability and booking."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Literal


@dataclass(frozen=True)
class Slot:
    """An open window. Both datetimes must be timezone-aware."""

    start: datetime
    end: datetime

    def __post_init__(self) -> None:
        if self.start.tzinfo is None or self.end.tzinfo is None:
            raise ValueError("Slot datetimes must be timezone-aware")
        if self.end <= self.start:
            raise ValueError("Slot end must be after start")


@dataclass(frozen=True)
class BookingResult:
    status: Literal["booked", "slot_taken", "failed"]
    event_id: str | None = None
    detail: str | None = None


class Calendar(ABC):
    """Calendar-agnostic availability and booking.

    Implementations: GoogleCalendarAdapter (M3), later Cal.com / Jobber / Housecall Pro.
    Callers are responsible for holding a per-tenant lock around
    check + book (see M3) so concurrent calls cannot double-book.
    """

    @abstractmethod
    async def free_slots(
        self,
        *,
        window_start: datetime,
        window_end: datetime,
        duration_minutes: int,
    ) -> list[Slot]:
        """Return open slots of the given duration within the window."""

    @abstractmethod
    async def is_free(self, slot: Slot) -> bool:
        """Re-check a single slot immediately before booking."""

    @abstractmethod
    async def book(
        self,
        slot: Slot,
        *,
        summary: str,
        description: str,
        idempotency_key: str,
    ) -> BookingResult:
        """Create an event. Repeating the same idempotency_key must not create a duplicate."""

    @abstractmethod
    async def cancel(self, event_id: str) -> None:
        """Delete or cancel an event."""
