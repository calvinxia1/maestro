"""Checkout backed by the database. This is what the API should call.

Each function locks the rows it needs, applies the rules in checkout.py and
commits. If anything raises, nothing is saved. Pass a connection that isn't
already in the middle of a transaction, and don't share it between threads.
"""

import uuid
from collections.abc import Sequence
from datetime import datetime

import checkout
import repository as repo
from order import Order
from ticket import Ticket


def start_purchase(
    conn, event_id: uuid.UUID, ticket_ids: Sequence[uuid.UUID], user_id: uuid.UUID, now: datetime
) -> Order:
    with conn, conn.cursor() as cur:
        event = repo.lock_event_shared(cur, event_id)
        tickets = repo.lock_tickets(cur, ticket_ids)
        order = checkout.start_checkout(event, tickets, user_id, now)
        repo.add_order(cur, order)
        repo.save_ticket_states(cur, tickets)
    return order


def complete_purchase(conn, order_id: uuid.UUID, now: datetime) -> Order:
    """Call after the card is authorized, and capture the payment afterwards."""
    with conn, conn.cursor() as cur:
        # An order's event never changes, so it's safe to look up before locking.
        event = repo.lock_event_shared(cur, repo.get_order(cur, order_id).event_id)
        order, tickets = _lock_order_and_tickets(cur, order_id)
        checkout.complete_checkout(event, order, tickets, now)
        _save(cur, order, tickets)
    return order


def cancel_purchase(conn, order_id: uuid.UUID) -> Order:
    with conn, conn.cursor() as cur:
        order, tickets = _lock_order_and_tickets(cur, order_id)
        checkout.cancel_checkout(order, tickets)
        _save(cur, order, tickets)
    return order


def refund_purchase(conn, order_id: uuid.UUID) -> Order:
    """Does not move money; the caller refunds the payment."""
    with conn, conn.cursor() as cur:
        order, tickets = _lock_order_and_tickets(cur, order_id)
        checkout.refund_order(order, tickets)
        _save(cur, order, tickets)
    return order


def expire_overdue_purchases(conn, now: datetime) -> int:
    """Close every unpaid order past its expiry. Run this on a schedule."""
    count = 0
    while True:
        with conn, conn.cursor() as cur:
            order = repo.lock_next_overdue_order(cur, now)
            if order is None:
                return count
            tickets = _lock_order_tickets(cur, order)
            checkout.expire_checkout(order, tickets, now)
            _save(cur, order, tickets)
        count += 1


def _lock_order_and_tickets(cur, order_id: uuid.UUID) -> tuple[Order, list[Ticket]]:
    order = repo.lock_order(cur, order_id)
    return order, _lock_order_tickets(cur, order)


def _lock_order_tickets(cur, order: Order) -> list[Ticket]:
    return repo.lock_tickets(cur, [line.ticket_id for line in order.lines])


def _save(cur, order: Order, tickets: Sequence[Ticket]) -> None:
    repo.save_order_status(cur, order)
    repo.save_ticket_states(cur, tickets)
