"""Tickets API (Milestone 7).

- GET /api/me/tickets: the buyer's tickets grouped by event, upcoming first.
- GET /api/me/tickets/{id}: one of the buyer's tickets with its QR token (others: 404).
- GET /api/tickets/public-keys: the Ed25519 public keys by key id, for the scanner (public).
- Milestone 11: POST /api/me/orders/{id}/email-tickets ("Email my tickets again", 3 an hour
  per order) and GET /api/me/tickets/{id}/calendar.ics ("Add to calendar").
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.db import get_session
from app.modules.events.timeutil import now_utc
from app.modules.identity import CurrentUser
from app.modules.tickets import service, signing
from app.modules.tickets.models import TicketStatus
from app.modules.tickets.schemas import (
    EventTicketsOut,
    MessageOut,
    MyTicketsOut,
    PublicKeyOut,
    PublicKeysOut,
    TicketEventOut,
    TicketOut,
    TicketSummaryOut,
)

router = APIRouter(prefix="/api", tags=["tickets"])

Db = Annotated[AsyncSession, Depends(get_session)]

RESEND_MAX_PER_ORDER = 3
RESEND_WINDOW_SECONDS = 60 * 60


@router.get("/me/tickets")
async def my_tickets(user: CurrentUser, db: Db) -> MyTicketsOut:
    now = now_utc()
    groups = await service.my_tickets(db, user.id, now=now)
    return MyTicketsOut(
        events=[
            EventTicketsOut(
                event=TicketEventOut.of(g.event, now=now),
                tickets=[TicketSummaryOut.of(t) for t in g.tickets],
            )
            for g in groups
        ]
    )


@router.get("/me/tickets/{ticket_id}")
async def my_ticket(ticket_id: uuid.UUID, user: CurrentUser, db: Db) -> TicketOut:
    ticket, event = await service.my_ticket(db, user.id, ticket_id)
    summary = TicketSummaryOut.of(ticket)
    return TicketOut(
        **summary.model_dump(),
        order_id=ticket.order_id,
        issued_at=ticket.issued_at,
        checked_in_at=ticket.checked_in_at,
        voided_at=ticket.voided_at,
        qr=(
            None
            if ticket.status == TicketStatus.VOID
            else signing.sign_token(ticket.id, ticket.event_id)
        ),
        event=TicketEventOut.of(event, now=now_utc()),
    )


@router.get("/me/tickets/{ticket_id}/calendar.ics")
async def calendar_file(ticket_id: uuid.UUID, user: CurrentUser, db: Db) -> Response:
    text, filename = await service.calendar_file(db, user.id, ticket_id, now=now_utc())
    return Response(
        text,
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/me/orders/{order_id}/email-tickets", status_code=status.HTTP_202_ACCEPTED)
async def email_tickets(order_id: uuid.UUID, user: CurrentUser, db: Db) -> MessageOut:
    tickets = await service.own_order_tickets(db, user.id, order_id)
    key = f"resend-tickets:{order_id}"
    if await ratelimit.hit(key, RESEND_WINDOW_SECONDS) > RESEND_MAX_PER_ORDER:
        seconds = await ratelimit.retry_after(key)
        minutes = max(1, -(-seconds // 60))
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "We've sent these tickets a few times already. "
            f"Try again in {minutes} minute{'s' if minutes != 1 else ''}.",
            headers={"Retry-After": str(seconds)},
        )
    await service.resend_tickets(db, tickets)
    return MessageOut(message=f"We've sent your tickets to {user.email} again.")


@router.get("/tickets/public-keys")
async def public_keys() -> PublicKeysOut:
    return PublicKeysOut(keys=[PublicKeyOut.model_validate(k) for k in signing.public_keys()])
