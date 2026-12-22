"""Issuing, voiding and showing tickets (D-048).

- `issue_for_order` runs inside the transaction that marks an order paid (payments calls it
  right after booking's settlement). One ticket per seat, inserted with ON CONFLICT DO
  NOTHING on (order_item_id, seat_number): a second confirmation of the same order finds the
  tickets already there and adds none. The confirmation email is queued in the same
  transaction (D-050).
- `void_order_tickets` (refunds) and the event-cancel hook void tickets in the caller's
  transaction, so a ticket is never left valid for money that went back.

This module never reads booking's tables: payments hands it a `PaidOrder`.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, case, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, NotFoundError
from app.modules import notify
from app.modules.events import inventory
from app.modules.events.timeutil import event_when
from app.modules.tickets import calendar, codes, signing
from app.modules.tickets.models import Ticket, TicketStatus, VoidReason

TICKET_NOT_FOUND = "Ticket not found."
CODE_ATTEMPTS = 5  # a repeated 40-bit code is ~never seen; retrying is the safety net


@dataclass(frozen=True)
class PaidItem:
    order_item_id: uuid.UUID
    tier_id: uuid.UUID | None
    tier_name: str
    quantity: int
    unit_price_paise: int


@dataclass(frozen=True)
class PaidOrder:
    order_id: uuid.UUID
    event_id: uuid.UUID
    user_id: uuid.UUID
    subtotal_paise: int
    discount_paise: int
    total_paise: int
    promo_code: str | None
    items: tuple[PaidItem, ...]


async def _ensure_tickets(db: AsyncSession, order: PaidOrder) -> None:
    for _ in range(CODE_ATTEMPTS):
        existing = set(
            (
                await db.execute(
                    select(Ticket.order_item_id, Ticket.seat_number).where(
                        Ticket.order_id == order.order_id
                    )
                )
            ).all()
        )
        missing = [
            {
                "order_id": order.order_id,
                "order_item_id": item.order_item_id,
                "seat_number": seat,
                "event_id": order.event_id,
                "tier_id": item.tier_id,
                "tier_name": item.tier_name,
                "user_id": order.user_id,
                "code": codes.new_code(),
            }
            for item in order.items
            for seat in range(1, item.quantity + 1)
            if (item.order_item_id, seat) not in existing
        ]
        if not missing:
            return
        # No conflict target: a seat issued already AND a (vanishingly rare) repeated code
        # are both skipped; the loop then fills any seat a repeated code left out.
        await db.execute(insert(Ticket).values(missing).on_conflict_do_nothing())
    raise RuntimeError(f"couldn't issue unique ticket codes for order {order.order_id}")


async def issue_for_order(db: AsyncSession, order: PaidOrder) -> list[Ticket]:
    """One valid ticket per seat, plus the confirmation email, in the caller's transaction.
    Safe to call again: nothing is added the second time."""
    await _ensure_tickets(db, order)
    issued = list(
        (
            await db.scalars(
                select(Ticket)
                .where(Ticket.order_id == order.order_id)
                .order_by(Ticket.created_at, Ticket.order_item_id, Ticket.seat_number)
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    event = (await inventory.event_details(db, {order.event_id}))[order.event_id]
    await notify.queue(
        db,
        notify.NotificationKind.TICKET_CONFIRMATION,
        user_id=order.user_id,
        ref_id=order.order_id,
        payload=_confirmation(order, event, issued),
    )
    return issued


def _confirmation(
    order: PaidOrder, event: inventory.EventDetails, issued: list[Ticket]
) -> dict[str, object]:
    """What the confirmation email shows, captured now (D-052)."""
    return {
        "event": {
            "title": event.title,
            "when": event_when(event.starts_at, event.timezone),
            "venue_name": event.venue_name,
            "venue_address": event.venue_address,
            "city": event.city,
        },
        "order": {
            "ref": str(order.order_id).split("-")[-1][-8:].upper(),
            "lines": [
                {
                    "name": i.tier_name,
                    "quantity": i.quantity,
                    "unit_price_paise": i.unit_price_paise,
                }
                for i in order.items
            ],
            "discount_paise": order.discount_paise,
            "promo_code": order.promo_code,
            "total_paise": order.total_paise,
        },
        "tickets": [
            {
                "id": str(t.id),
                "code": codes.display(t.code),
                "tier_name": t.tier_name,
                "token": signing.sign_token(t.id, t.event_id),
            }
            for t in issued
        ],
        "tickets_url": f"{get_settings().frontend_url.rstrip('/')}/tickets",
    }


async def void_order_tickets(db: AsyncSession, order_id: uuid.UUID, *, reason: str) -> int:
    """Void an order's tickets that aren't void yet (refunds). Returns how many changed."""
    return await _void(db, Ticket.order_id == order_id, reason)


async def void_event_tickets(db: AsyncSession, event_id: uuid.UUID) -> int:
    """The event was cancelled: every ticket for it is void (runs in the cancel transaction)."""
    return await _void(db, Ticket.event_id == event_id, VoidReason.EVENT_CANCELLED)


async def _void(db: AsyncSession, where: object, reason: str) -> int:
    result = await db.execute(
        update(Ticket)
        .where(where, Ticket.status != TicketStatus.VOID)  # type: ignore[arg-type]
        .values(status=TicketStatus.VOID, voided_at=func.now(), void_reason=reason)
    )
    return int(getattr(result, "rowcount", 0) or 0)


inventory.on_event_cancelled(void_event_tickets)


# --- "Event changed" emails (Milestone 11) -------------------------------------------------


def _holders(event_id: uuid.UUID) -> Select[uuid.UUID]:
    """Everyone holding at least one valid ticket for the event (void tickets don't count)."""
    return (
        select(Ticket.user_id)
        .where(Ticket.event_id == event_id, Ticket.status == TicketStatus.VALID)
        .distinct()
    )


@inventory.counts_ticket_holders
async def count_ticket_holders(db: AsyncSession, event_id: uuid.UUID) -> int:
    return int(
        await db.scalar(select(func.count()).select_from(_holders(event_id).subquery())) or 0
    )


@inventory.on_event_changed
async def email_ticket_holders(db: AsyncSession, change: inventory.EventChange) -> int:
    """One "event changed" email per holder, in the saving transaction. The ref_id comes from
    the change id and the user, so retrying the same change never emails twice, while a
    second change is a new email."""
    queued = 0
    for user_id in await db.scalars(_holders(change.event_id)):
        note = await notify.queue(
            db,
            notify.NotificationKind.EVENT_CHANGED,
            user_id=user_id,
            ref_id=uuid.uuid5(change.change_id, str(user_id)),
            payload=change.payload,
        )
        queued += note is not None
    return queued


# --- The buyer's tickets ------------------------------------------------------------------


@dataclass(frozen=True)
class EventTickets:
    event: inventory.EventDetails
    is_past: bool
    tickets: list[Ticket]


async def my_tickets(db: AsyncSession, user_id: uuid.UUID, *, now: datetime) -> list[EventTickets]:
    """The buyer's tickets grouped by event: upcoming events first (soonest first), then
    past ones (most recent first)."""
    rows = list(
        (
            await db.scalars(
                select(Ticket)
                .where(Ticket.user_id == user_id)
                .order_by(
                    case((Ticket.status == TicketStatus.VOID, 1), else_=0),
                    Ticket.created_at,
                    Ticket.seat_number,
                )
            )
        ).all()
    )
    events = await inventory.event_details(db, {t.event_id for t in rows})
    grouped: dict[uuid.UUID, list[Ticket]] = {}
    for ticket in rows:
        grouped.setdefault(ticket.event_id, []).append(ticket)
    groups = [
        EventTickets(event=events[eid], is_past=events[eid].ends_at <= now, tickets=tickets)
        for eid, tickets in grouped.items()
        if eid in events
    ]
    upcoming = sorted((g for g in groups if not g.is_past), key=lambda g: g.event.starts_at)
    past = sorted((g for g in groups if g.is_past), key=lambda g: g.event.starts_at, reverse=True)
    return upcoming + past


async def my_ticket(
    db: AsyncSession, user_id: uuid.UUID, ticket_id: uuid.UUID
) -> tuple[Ticket, inventory.EventDetails]:
    """One of the buyer's own tickets (anyone else's: 404, so ids can't be probed)."""
    ticket = await db.scalar(
        select(Ticket).where(Ticket.id == ticket_id, Ticket.user_id == user_id)
    )
    events = await inventory.event_details(db, {ticket.event_id}) if ticket else {}
    if ticket is None or ticket.event_id not in events:
        raise NotFoundError(TICKET_NOT_FOUND)
    return ticket, events[ticket.event_id]


# --- Ticket extras (Milestone 11) ----------------------------------------------------------

ORDER_NOT_FOUND = "Order not found."


async def own_order_tickets(
    db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID
) -> list[Ticket]:
    """The buyer's tickets of one order (anyone else's order: 404, as if it didn't exist)."""
    tickets = list(
        (
            await db.scalars(
                select(Ticket)
                .where(Ticket.order_id == order_id, Ticket.user_id == user_id)
                .order_by(Ticket.created_at, Ticket.order_item_id, Ticket.seat_number)
            )
        ).all()
    )
    if not tickets:
        raise NotFoundError(ORDER_NOT_FOUND)
    return tickets


async def resend_tickets(db: AsyncSession, tickets: list[Ticket]) -> uuid.UUID:
    """ "Email my tickets again": a new email with the order's still-valid tickets, through the
    outbox. Its own kind and a fresh ref_id each time, so the original confirmation
    (ticket_confirmation, ref_id = order id) is never touched."""
    valid = [t for t in tickets if t.status == TicketStatus.VALID]
    if not valid:
        raise ConflictError("This order has no valid tickets to send.")
    order_id, user_id, event_id = valid[0].order_id, valid[0].user_id, valid[0].event_id
    event = (await inventory.event_details(db, {event_id}))[event_id]
    request_id = uuid.uuid7()
    await notify.queue(
        db,
        notify.NotificationKind.TICKET_RESEND,
        user_id=user_id,
        ref_id=request_id,
        payload={
            "event": {
                "title": event.title,
                "when": event_when(event.starts_at, event.timezone),
                "venue_name": event.venue_name,
                "venue_address": event.venue_address,
                "city": event.city,
            },
            "order_ref": str(order_id).split("-")[-1][-8:].upper(),
            "tickets": [
                {
                    "id": str(t.id),
                    "code": codes.display(t.code),
                    "tier_name": t.tier_name,
                    "token": signing.sign_token(t.id, t.event_id),
                }
                for t in valid
            ],
            "tickets_url": f"{get_settings().frontend_url.rstrip('/')}/tickets",
        },
    )
    await db.commit()
    await notify.send_soon(db)
    return request_id


async def calendar_file(
    db: AsyncSession, user_id: uuid.UUID, ticket_id: uuid.UUID, *, now: datetime
) -> tuple[str, str]:
    """The .ics text and a file name for one of the buyer's valid tickets to an event that
    hasn't ended."""
    ticket, event = await my_ticket(db, user_id, ticket_id)
    if ticket.status != TicketStatus.VALID or event.ends_at <= now:
        raise ConflictError("Only a valid ticket for an upcoming event can go in a calendar.")
    text = calendar.build_ics(
        event_id=event.id,
        title=event.title,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        venue_name=event.venue_name,
        venue_address=event.venue_address,
        city=event.city,
        ticket_url=f"{get_settings().frontend_url.rstrip('/')}/tickets/{ticket.id}",
        code=codes.display(ticket.code),
        tier_name=ticket.tier_name,
        now=now,
    )
    return text, f"{event.slug}.ics"
