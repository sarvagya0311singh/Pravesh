"""Responses of the tickets API."""

import uuid
from datetime import datetime

from pydantic import BaseModel

from app.modules.events.inventory import EventDetails
from app.modules.events.timeutil import to_local
from app.modules.tickets import codes
from app.modules.tickets.models import Ticket, TicketStatus


class TicketEventOut(BaseModel):
    slug: str
    title: str
    status: str
    starts_at: datetime
    ends_at: datetime
    starts_at_local: datetime
    timezone: str
    venue_name: str
    venue_address: str
    city: str
    is_past: bool

    @classmethod
    def of(cls, event: EventDetails, *, now: datetime) -> TicketEventOut:
        return cls(
            slug=event.slug,
            title=event.title,
            status=event.status.value,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            starts_at_local=to_local(event.starts_at, event.timezone),
            timezone=event.timezone,
            venue_name=event.venue_name,
            venue_address=event.venue_address,
            city=event.city,
            is_past=event.ends_at <= now,
        )


class TicketSummaryOut(BaseModel):
    id: uuid.UUID
    code: str  # XXXX-XXXX
    tier_name: str
    status: TicketStatus
    void_reason: str | None

    @classmethod
    def of(cls, ticket: Ticket) -> TicketSummaryOut:
        return cls(
            id=ticket.id,
            code=codes.display(ticket.code),
            tier_name=ticket.tier_name,
            status=ticket.status,
            void_reason=ticket.void_reason,
        )


class EventTicketsOut(BaseModel):
    event: TicketEventOut
    tickets: list[TicketSummaryOut]


class MyTicketsOut(BaseModel):
    events: list[EventTicketsOut]


class TicketOut(TicketSummaryOut):
    order_id: uuid.UUID
    issued_at: datetime
    checked_in_at: datetime | None
    voided_at: datetime | None
    # The signed QR text (D-049). None for a void ticket: there is nothing to scan.
    qr: str | None
    event: TicketEventOut


class PublicKeyOut(BaseModel):
    key_id: int
    algorithm: str
    public_key: str  # base64url of the raw 32-byte Ed25519 public key


class PublicKeysOut(BaseModel):
    keys: list[PublicKeyOut]


class MessageOut(BaseModel):
    message: str
