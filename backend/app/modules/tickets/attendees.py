"""The attendee list (Milestone 9, D-060): one row per ticket of an event, searchable and
filterable, in pages for the screen and in keyset batches for the CSV export.

Names and emails live in identity, and paid-at in booking: this module only returns ids for
those, and the dashboard module adds them through those modules' public functions. Search by
name or email asks identity for a subquery of matching user ids, so it stays one SQL query.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules import identity
from app.modules.tickets import codes
from app.modules.tickets.models import Ticket, TicketStatus

_CODE_PREFIX = re.compile(r"^[0-9A-HJKMNP-TV-Z]{4,8}$")


@dataclass(frozen=True)
class AttendeeFilter:
    q: str | None = None
    tier_id: uuid.UUID | None = None
    status: TicketStatus | None = None


@dataclass(frozen=True)
class AttendeeTicket:
    id: uuid.UUID
    code: str  # shown as XXXX-XXXX
    tier_id: uuid.UUID | None
    tier_name: str
    status: TicketStatus
    void_reason: str | None
    checked_in_at: datetime | None
    checked_in_by: uuid.UUID | None
    user_id: uuid.UUID
    order_id: uuid.UUID


def _conditions(event_id: uuid.UUID, f: AttendeeFilter) -> list[ColumnElement[bool]]:
    where: list[ColumnElement[bool]] = [Ticket.event_id == event_id]
    if f.tier_id is not None:
        where.append(Ticket.tier_id == f.tier_id)
    if f.status is not None:
        where.append(Ticket.status == f.status)
    q = (f.q or "").strip()
    if q:
        matches: list[ColumnElement[bool]] = [Ticket.user_id.in_(identity.user_ids_matching(q))]
        typed = codes.normalise(q)
        if _CODE_PREFIX.match(typed):  # only Crockford letters: safe as a LIKE prefix
            matches.append(Ticket.code.startswith(typed))
        where.append(or_(*matches))
    return where


def _ticket(row: Any) -> AttendeeTicket:
    return AttendeeTicket(
        id=row.id,
        code=codes.display(row.code),
        tier_id=row.tier_id,
        tier_name=row.tier_name,
        status=row.status,
        void_reason=row.void_reason,
        checked_in_at=row.checked_in_at,
        checked_in_by=row.checked_in_by,
        user_id=row.user_id,
        order_id=row.order_id,
    )


async def attendee_page(
    db: AsyncSession, event_id: uuid.UUID, f: AttendeeFilter, *, page: int, per_page: int
) -> tuple[int, list[AttendeeTicket]]:
    """(total matching, this page's tickets in issue order)."""
    where = _conditions(event_id, f)
    total = await db.scalar(select(func.count()).select_from(Ticket).where(*where)) or 0
    rows = await db.scalars(
        select(Ticket)
        .where(*where)
        .order_by(Ticket.id)
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    return total, [_ticket(r) for r in rows]


async def attendee_batch(
    db: AsyncSession, event_id: uuid.UUID, *, after: uuid.UUID | None, limit: int
) -> list[AttendeeTicket]:
    """The next `limit` tickets of the event after `after`, in id order (keyset paging)."""
    stmt = select(Ticket).where(Ticket.event_id == event_id).order_by(Ticket.id).limit(limit)
    if after is not None:
        stmt = stmt.where(Ticket.id > after)
    return [_ticket(r) for r in await db.scalars(stmt)]
