import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import assert_never


class TicketNotAvailable(Exception):
    def __init__(self, label: str):
        super().__init__(f"Ticket '{label}' is not available")


class InvalidRelease(Exception):
    def __init__(self, label: str, state: object):
        super().__init__(f"Cannot release ticket '{label}' in state {state}")


class InvalidSale(Exception):
    def __init__(self, label: str, state: object):
        super().__init__(f"Cannot sell ticket '{label}' in state {state}")


class InvalidRefund(Exception):
    def __init__(self, label: str, state: object):
        super().__init__(f"Cannot refund ticket '{label}' in state {state}")


@dataclass(frozen=True)
class Available:
    pass


@dataclass(frozen=True)
class Held:
    order_id: uuid.UUID
    until: datetime


@dataclass(frozen=True)
class Sold:
    order_id: uuid.UUID
    sold_at: datetime


TicketState = Available | Held | Sold


@dataclass
class Ticket:
    event_id: uuid.UUID
    label: str
    price: int  # price in cents  
    state: TicketState = field(default_factory=Available)
    id: uuid.UUID = field(default_factory=uuid.uuid7)

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("Label cannot be empty")
        if self.price < 0:
            raise ValueError("Price cannot be negative")

    def is_available(self, now: datetime) -> bool:
        """True if anyone could take this ticket right now."""
        match self.state:
            case Available():
                return True
            case Held(until=until):
                return now >= until      # expired holds count as available
            case Sold():
                return False
            case _:
                assert_never(self.state)

    def hold(self, order_id: uuid.UUID, until: datetime, now: datetime) -> None:
        if until <= now:
            raise ValueError("Hold must end in the future")
        if not self.is_available(now):
            raise TicketNotAvailable(self.label)
        self.state = Held(order_id, until)

    def release(self, order_id: uuid.UUID) -> None:
        match self.state:
            case Held(order_id=holder) if holder == order_id:
                self.state = Available()
            case _:
                raise InvalidRelease(self.label, self.state)

    def mark_sold(self, order_id: uuid.UUID, now: datetime) -> None:
        match self.state:
            case Held(order_id=holder, until=until) if holder == order_id and now < until:
                self.state = Sold(order_id, now)
            case _:
                raise InvalidSale(self.label, self.state)

    def refund(self, order_id: uuid.UUID) -> None:
        """Undo a sale, putting the ticket back up for sale."""
        match self.state:
            case Sold(order_id=buyer) if buyer == order_id:
                self.state = Available()
            case _:
                raise InvalidRefund(self.label, self.state)
