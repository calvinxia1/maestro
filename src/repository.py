"""Load and save objects. Every function takes a cursor and never commits.

Functions named lock_* keep other transactions from changing the rows until this
one ends. To avoid deadlocks, always lock in this order: event, order, tickets.
"""

import uuid
from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import assert_never

from psycopg2.extras import execute_values

from event import Event, EventStatus
from order import Order, OrderLine, OrderStatus
from ticket import Available, Held, Sold, Ticket, TicketState
from user import User
from venue import Venue


class NotFound(Exception):
    def __init__(self, kind: str, id: object):
        super().__init__(f"{kind} {id} not found")


# --- users ---

def add_user(cur, user: User) -> None:
    cur.execute(
        "INSERT INTO users (id, first_name, last_name, email, created_at)"
        " VALUES (%s, %s, %s, %s, %s)",
        (user.id, user.first_name, user.last_name, user.email, user.created_at),
    )


def get_user(cur, user_id: uuid.UUID) -> User:
    cur.execute(
        "SELECT first_name, last_name, email, created_at FROM users WHERE id = %s",
        (user_id,),
    )
    return User(*_one(cur, "User", user_id), id=user_id)


# --- venues ---

_VENUE_COLUMNS = (
    "name, address_line1, city, region, postal_code, country_code, timezone,"
    " address_line2, latitude, longitude, id"
)


def add_venue(cur, venue: Venue) -> None:
    cur.execute(
        f"INSERT INTO venues ({_VENUE_COLUMNS})"
        " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (
            venue.name, venue.address_line1, venue.city, venue.region,
            venue.postal_code, venue.country_code, venue.timezone,
            venue.address_line2, venue.latitude, venue.longitude, venue.id,
        ),
    )


def get_venue(cur, venue_id: uuid.UUID) -> Venue:
    cur.execute(f"SELECT {_VENUE_COLUMNS} FROM venues WHERE id = %s", (venue_id,))
    return Venue(*_one(cur, "Venue", venue_id))


# --- events ---

def add_event(cur, event: Event) -> None:
    cur.execute(
        "INSERT INTO events (id, name, venue_id, starts_at, on_sale_at, status, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            event.id, event.name, event.venue_id, event.starts_at,
            event.on_sale_at, event.status.value, event.created_at,
        ),
    )


def save_event_status(cur, event: Event) -> None:
    cur.execute(
        "UPDATE events SET status = %s WHERE id = %s", (event.status.value, event.id)
    )


def get_event(cur, event_id: uuid.UUID) -> Event:
    return _select_event(cur, event_id, "")


def lock_event(cur, event_id: uuid.UUID) -> Event:
    """Lock an event in order to change it."""
    return _select_event(cur, event_id, "FOR UPDATE")


def lock_event_shared(cur, event_id: uuid.UUID) -> Event:
    """Stop an event changing (e.g. being cancelled) without blocking other buyers."""
    return _select_event(cur, event_id, "FOR SHARE")


def _select_event(cur, event_id: uuid.UUID, lock: str) -> Event:
    cur.execute(
        "SELECT name, venue_id, starts_at, on_sale_at, status, created_at"
        f" FROM events WHERE id = %s {lock}",
        (event_id,),
    )
    name, venue_id, starts_at, on_sale_at, status, created_at = _one(cur, "Event", event_id)
    return Event(
        name, venue_id, starts_at, on_sale_at, EventStatus(status), created_at, id=event_id
    )


# --- tickets ---

_TICKET_COLUMNS = "id, event_id, label, price, state, order_id, held_until, sold_at"


def add_tickets(cur, tickets: Iterable[Ticket]) -> None:
    execute_values(
        cur,
        f"INSERT INTO tickets ({_TICKET_COLUMNS}) VALUES %s",
        [
            (t.id, t.event_id, t.label, t.price, *_state_to_columns(t.state))
            for t in tickets
        ],
    )


def get_event_tickets(cur, event_id: uuid.UUID) -> list[Ticket]:
    cur.execute(
        f"SELECT {_TICKET_COLUMNS} FROM tickets WHERE event_id = %s ORDER BY label",
        (event_id,),
    )
    return [_row_to_ticket(row) for row in cur.fetchall()]


def lock_tickets(cur, ticket_ids: Sequence[uuid.UUID]) -> list[Ticket]:
    """Lock tickets in id order, so overlapping requests can't deadlock."""
    cur.execute(
        f"SELECT {_TICKET_COLUMNS} FROM tickets"
        " WHERE id = ANY(%s::uuid[]) ORDER BY id FOR UPDATE",
        (list(ticket_ids),),
    )
    tickets = [_row_to_ticket(row) for row in cur.fetchall()]
    missing = set(ticket_ids) - {ticket.id for ticket in tickets}
    if missing:
        raise NotFound("Ticket", min(missing))
    return tickets


def save_ticket_states(cur, tickets: Iterable[Ticket]) -> None:
    for ticket in tickets:
        cur.execute(
            "UPDATE tickets SET state = %s, order_id = %s, held_until = %s, sold_at = %s"
            " WHERE id = %s",
            (*_state_to_columns(ticket.state), ticket.id),
        )


def _state_to_columns(state: TicketState) -> tuple:
    """(state, order_id, held_until, sold_at)"""
    match state:
        case Available():
            return ("available", None, None, None)
        case Held(order_id=order_id, until=until):
            return ("held", order_id, until, None)
        case Sold(order_id=order_id, sold_at=sold_at):
            return ("sold", order_id, None, sold_at)
        case _:
            assert_never(state)


def _row_to_ticket(row: tuple) -> Ticket:
    id, event_id, label, price, state, order_id, held_until, sold_at = row
    match state:
        case "available":
            ticket_state = Available()
        case "held":
            ticket_state = Held(order_id, held_until)
        case "sold":
            ticket_state = Sold(order_id, sold_at)
        case _:
            raise ValueError(f"Unknown ticket state: {state}")
    return Ticket(event_id, label, price, ticket_state, id)


# --- orders ---

def add_order(cur, order: Order) -> None:
    cur.execute(
        "INSERT INTO orders (id, user_id, event_id, status, expires_at, created_at)"
        " VALUES (%s, %s, %s, %s, %s, %s)",
        (
            order.id, order.user_id, order.event_id, order.status.value,
            order.expires_at, order.created_at,
        ),
    )
    execute_values(
        cur,
        "INSERT INTO order_lines (order_id, ticket_id, price) VALUES %s",
        [(order.id, line.ticket_id, line.price) for line in order.lines],
    )


def save_order_status(cur, order: Order) -> None:
    cur.execute(
        "UPDATE orders SET status = %s WHERE id = %s", (order.status.value, order.id)
    )


def get_order(cur, order_id: uuid.UUID) -> Order:
    return _select_order(cur, order_id, "")


def lock_order(cur, order_id: uuid.UUID) -> Order:
    return _select_order(cur, order_id, "FOR UPDATE")


def lock_next_overdue_order(cur, now: datetime) -> Order | None:
    """Lock one unpaid order past its expiry, skipping any that are in use."""
    cur.execute(
        "SELECT id FROM orders WHERE status = 'pending' AND expires_at <= %s"
        " ORDER BY expires_at LIMIT 1 FOR UPDATE SKIP LOCKED",
        (now,),
    )
    row = cur.fetchone()
    return get_order(cur, row[0]) if row else None


def _select_order(cur, order_id: uuid.UUID, lock: str) -> Order:
    cur.execute(
        "SELECT user_id, event_id, expires_at, status, created_at"
        f" FROM orders WHERE id = %s {lock}",
        (order_id,),
    )
    user_id, event_id, expires_at, status, created_at = _one(cur, "Order", order_id)
    cur.execute(
        "SELECT ticket_id, price FROM order_lines WHERE order_id = %s ORDER BY ticket_id",
        (order_id,),
    )
    lines = [OrderLine(ticket_id, price) for ticket_id, price in cur.fetchall()]
    return Order(
        user_id, event_id, expires_at, lines, OrderStatus(status), created_at, id=order_id
    )


def _one(cur, kind: str, id: uuid.UUID) -> tuple:
    row = cur.fetchone()
    if row is None:
        raise NotFound(kind, id)
    return row
