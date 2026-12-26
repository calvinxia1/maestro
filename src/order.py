import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import StrEnum

from entity import Entity
from event import _require_aware
from ticket import Ticket


class OrderStatus(StrEnum):
    PENDING = "pending"        # tickets held, awaiting payment
    PAID = "paid"
    EXPIRED = "expired"        # not paid before expires_at
    CANCELLED = "cancelled"    # abandoned before payment
    REFUNDED = "refunded"


class InvalidOrderTransition(Exception):
    def __init__(self, current: OrderStatus, new: OrderStatus):
        super().__init__(f"Illegal order transition: {current} -> {new}")


class OrderNotEditable(Exception):
    def __init__(self, status: OrderStatus):
        super().__init__(f"Cannot change tickets on an order that is {status}")


class OrderExpired(Exception):
    def __init__(self, expires_at: datetime):
        super().__init__(f"Order expired at {expires_at.isoformat()}")


_ALLOWED_TRANSITIONS: dict[OrderStatus, set[OrderStatus]] = {
    OrderStatus.PENDING: {OrderStatus.PAID, OrderStatus.EXPIRED, OrderStatus.CANCELLED},
    OrderStatus.PAID: {OrderStatus.REFUNDED},
    OrderStatus.EXPIRED: set(),
    OrderStatus.CANCELLED: set(),
    OrderStatus.REFUNDED: set(),
}


@dataclass(frozen=True)
class OrderLine:
    ticket_id: uuid.UUID
    price: int  # cents, copied when added so later price changes don't affect the order

    def __post_init__(self) -> None:
        if self.price < 0:
            raise ValueError("Price cannot be negative")


@dataclass(eq=False)
class Order(Entity):
    """One user's purchase of specific tickets to a single event.

    The order only records tickets. Holding, releasing and selling them is
    done on Ticket, using this order's id.
    """

    user_id: uuid.UUID
    event_id: uuid.UUID
    expires_at: datetime  # should match the `until` of the ticket holds
    lines: list[OrderLine] = field(default_factory=list)
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc), repr=False
    )

    def __post_init__(self) -> None:
        _require_aware(self.expires_at, "expires_at")
        _require_aware(self.created_at, "created_at")

        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be after created_at")

        if len({line.ticket_id for line in self.lines}) != len(self.lines):
            raise ValueError("An order cannot contain the same ticket twice")

    # --- derived, never stored ---

    @property
    def total(self) -> int:
        """Total in cents."""
        return sum(line.price for line in self.lines)

    def is_expired(self, now: datetime) -> bool:
        """True if the order can no longer be paid, even if not yet marked expired."""
        return self.status == OrderStatus.EXPIRED or (
            self.status == OrderStatus.PENDING and now >= self.expires_at
        )

    # --- tickets ---

    def add_ticket(self, ticket: Ticket, now: datetime) -> None:
        self._require_editable()
        if self.is_expired(now):
            raise OrderExpired(self.expires_at)
        if ticket.event_id != self.event_id:
            raise ValueError(f"Ticket '{ticket.label}' is for a different event")
        if any(line.ticket_id == ticket.id for line in self.lines):
            raise ValueError(f"Ticket '{ticket.label}' is already in the order")
        self.lines.append(OrderLine(ticket.id, ticket.price))

    def remove_ticket(self, ticket_id: uuid.UUID) -> None:
        self._require_editable()
        for line in self.lines:
            if line.ticket_id == ticket_id:
                self.lines.remove(line)
                return
        raise ValueError(f"Ticket {ticket_id} is not in the order")

    def _require_editable(self) -> None:
        if self.status != OrderStatus.PENDING:
            raise OrderNotEditable(self.status)

    # --- state transitions ---

    def _transition(self, new: OrderStatus) -> None:
        if new not in _ALLOWED_TRANSITIONS[self.status]:
            raise InvalidOrderTransition(self.status, new)
        self.status = new

    def mark_paid(self, now: datetime) -> None:
        if self.is_expired(now):
            raise OrderExpired(self.expires_at)
        if self.status == OrderStatus.PENDING and not self.lines:
            raise ValueError("Cannot pay for an empty order")
        self._transition(OrderStatus.PAID)

    def expire(self, now: datetime) -> None:
        if now < self.expires_at:
            raise ValueError("Order has not reached its expiry time")
        self._transition(OrderStatus.EXPIRED)

    def cancel(self) -> None:
        self._transition(OrderStatus.CANCELLED)

    def refund(self) -> None:
        self._transition(OrderStatus.REFUNDED)
