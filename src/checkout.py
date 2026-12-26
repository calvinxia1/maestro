"""Checkout: the steps that change an order and its tickets together.

These functions only change objects in memory. To prevent double-selling, the
caller must load the rows with a lock (SELECT ... FOR UPDATE), call one of these
functions, and save the results, all in one database transaction.

Payment order: start_checkout -> authorize card -> complete_checkout and commit
-> capture payment. If complete_checkout raises, void the authorization.
"""

import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import datetime, timedelta

from event import Event, EventStatus
from order import Order
from ticket import Held, Ticket

HOLD_DURATION = timedelta(minutes=10)


class EventNotOnSale(Exception):
    def __init__(self, name: str):
        super().__init__(f"Event '{name}' is not on sale")


class EventCancelled(Exception):
    def __init__(self, name: str):
        super().__init__(f"Event '{name}' has been cancelled")


def start_checkout(
    event: Event,
    tickets: Sequence[Ticket],
    user_id: uuid.UUID,
    now: datetime,
    hold_for: timedelta = HOLD_DURATION,
) -> Order:
    """Hold every ticket for a new pending order, or hold none and raise."""
    if not event.is_on_sale(now):
        raise EventNotOnSale(event.name)
    if not tickets:
        raise ValueError("Select at least one ticket")

    order = Order(user_id, event.id, expires_at=now + hold_for, created_at=now)
    with _all_or_nothing(order, tickets):
        for ticket in tickets:
            order.add_ticket(ticket, now)
            ticket.hold(order.id, order.expires_at, now)
    return order


def complete_checkout(
    event: Event, order: Order, tickets: Sequence[Ticket], now: datetime
) -> None:
    """Mark the order paid and all its tickets sold."""
    _require_same_event(event, order)
    _require_order_tickets(order, tickets)
    if event.status == EventStatus.CANCELLED:
        raise EventCancelled(event.name)

    with _all_or_nothing(order, tickets):
        order.mark_paid(now)
        for ticket in tickets:
            ticket.mark_sold(order.id, now)


def cancel_checkout(order: Order, tickets: Sequence[Ticket]) -> None:
    """Abandon an unpaid order and free its tickets."""
    _require_order_tickets(order, tickets)
    order.cancel()
    _release_holds(order, tickets)


def expire_checkout(order: Order, tickets: Sequence[Ticket], now: datetime) -> None:
    """Close an unpaid order whose time ran out and free its tickets."""
    _require_order_tickets(order, tickets)
    order.expire(now)
    _release_holds(order, tickets)


def refund_order(order: Order, tickets: Sequence[Ticket]) -> None:
    """Refund a whole paid order and put its tickets back up for sale.

    This does not move money; the caller refunds the payment.
    """
    _require_order_tickets(order, tickets)
    with _all_or_nothing(order, tickets):
        order.refund()
        for ticket in tickets:
            ticket.refund(order.id)


def _release_holds(order: Order, tickets: Sequence[Ticket]) -> None:
    for ticket in tickets:
        # Once a hold expires another order can take the ticket, so skip
        # any that are no longer ours.
        if isinstance(ticket.state, Held) and ticket.state.order_id == order.id:
            ticket.release(order.id)


def _require_same_event(event: Event, order: Order) -> None:
    if order.event_id != event.id:
        raise ValueError("Order is for a different event")


def _require_order_tickets(order: Order, tickets: Sequence[Ticket]) -> None:
    expected = sorted(line.ticket_id for line in order.lines)
    if sorted(ticket.id for ticket in tickets) != expected:
        raise ValueError("Tickets do not match the order")


@contextmanager
def _all_or_nothing(order: Order, tickets: Sequence[Ticket]) -> Iterator[None]:
    """Restore the order's status and every ticket's state if anything raises."""
    status = order.status
    states = [ticket.state for ticket in tickets]
    try:
        yield
    except BaseException:
        order.status = status
        for ticket, state in zip(tickets, states):
            ticket.state = state
        raise
