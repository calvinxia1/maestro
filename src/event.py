import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum

from entity import Entity


class EventStatus(StrEnum):
    ACTIVE = "active"          # not cancelled, not sold out
    SOLD_OUT = "sold_out"
    CANCELLED = "cancelled"


class InvalidEventTransition(Exception):
    def __init__(self, current: EventStatus, new: EventStatus):
        super().__init__(f"Illegal event transition: {current} -> {new}")


_ALLOWED_TRANSITIONS: dict[EventStatus, set[EventStatus]] = {
    EventStatus.ACTIVE: {EventStatus.SOLD_OUT, EventStatus.CANCELLED},
    EventStatus.SOLD_OUT: {EventStatus.ACTIVE, EventStatus.CANCELLED},  # a hold expired
    EventStatus.CANCELLED: set(),
}


def _require_aware(value: datetime, label: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{label} must be timezone-aware")


@dataclass(eq=False)
class Event(Entity):
    name: str
    venue_id: uuid.UUID
    starts_at: datetime
    on_sale_at: datetime
    status: EventStatus = EventStatus.ACTIVE
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc), repr=False
    )

    def __post_init__(self) -> None:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("name cannot be empty")

        _require_aware(self.starts_at, "starts_at")
        _require_aware(self.on_sale_at, "on_sale_at")
        _require_aware(self.created_at, "created_at")

        if self.on_sale_at >= self.starts_at:
            raise ValueError("on_sale_at must be before starts_at")

    # --- time-based questions (derived, never stored) ---

    def is_on_sale(self, now: datetime) -> bool:
        return (
            self.status == EventStatus.ACTIVE
            and self.on_sale_at <= now < self.starts_at
        )

    def has_started(self, now: datetime) -> bool:
        return now >= self.starts_at

    # --- state transitions ---

    def _transition(self, new: EventStatus) -> None:
        if new not in _ALLOWED_TRANSITIONS[self.status]:
            raise InvalidEventTransition(self.status, new)
        self.status = new

    def mark_sold_out(self) -> None:
        self._transition(EventStatus.SOLD_OUT)

    def reopen(self) -> None:
        self._transition(EventStatus.ACTIVE)

    def cancel(self) -> None:
        self._transition(EventStatus.CANCELLED)