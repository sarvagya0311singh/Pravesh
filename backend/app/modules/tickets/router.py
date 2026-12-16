"""Tickets API (Milestone 7).

- GET /api/me/tickets: the buyer's tickets grouped by event, upcoming first.
- GET /api/me/tickets/{id}: one of the buyer's tickets with its QR token (others: 404).
- GET /api/tickets/public-keys: the Ed25519 public keys by key id, for the scanner (public).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.events.timeutil import now_utc
from app.modules.identity import CurrentUser
from app.modules.tickets import service, signing
from app.modules.tickets.models import TicketStatus
from app.modules.tickets.schemas import (
    EventTicketsOut,
    MyTicketsOut,
    PublicKeyOut,
    PublicKeysOut,
    TicketEventOut,
    TicketOut,
    TicketSummaryOut,
)

router = APIRouter(prefix="/api", tags=["tickets"])

Db = Annotated[AsyncSession, Depends(get_session)]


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


@router.get("/tickets/public-keys")
async def public_keys() -> PublicKeysOut:
    return PublicKeysOut(keys=[PublicKeyOut.model_validate(k) for k in signing.public_keys()])
