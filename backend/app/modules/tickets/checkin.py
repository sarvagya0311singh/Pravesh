"""Check-in at the door (Milestone 8, D-055).

A scan finds the ticket (a QR token's signature is checked first, or a typed short code is
looked up) and then admits it with ONE conditional statement:

    UPDATE tickets SET status='used', checked_in_at=now, checked_in_by=:user
    WHERE id=:id AND event_id=:event AND status='valid' RETURNING ...

Postgres locks the row for the update and re-checks `status='valid'` on the latest committed
version, so when two phones scan the same ticket at once, the second waits for the first and
then matches nothing: exactly one of them gets "valid". Zero rows is then explained by a plain
read: already used (when, and by whom), void (why), or no such ticket.

Who may scan comes from the events module (`staff.scan_access`); this module never reads its
tables. Names come from identity's `names_for`: the buyer's first name, the staff member's
display name, nothing else personal.
"""

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.modules.events.models import EventStatus
from app.modules.events.staff import ScanEvent, ScanRole
from app.modules.events.timeutil import event_when
from app.modules.identity import names_for
from app.modules.tickets import codes, signing
from app.modules.tickets.models import ScanResult, Ticket, TicketCheckin, TicketStatus

OPENS_BEFORE_START = timedelta(hours=12)
CLOSES_AFTER_END = timedelta(hours=6)
RECENT_SCANS = 10
_CODE = re.compile(r"^[0-9A-HJKMNP-TV-Z]{8}$")


# --- The scan window ----------------------------------------------------------------------


def opens_at(event: ScanEvent) -> datetime:
    return event.starts_at - OPENS_BEFORE_START


def closes_at(event: ScanEvent) -> datetime:
    return event.ends_at + CLOSES_AFTER_END


def is_open(event: ScanEvent, now: datetime) -> bool:
    return event.status == EventStatus.PUBLISHED and opens_at(event) <= now <= closes_at(event)


def ensure_open(event: ScanEvent, now: datetime) -> None:
    """Refuse scanning outside 12 hours before the start to 6 hours after the end, and for
    cancelled (or unpublished) events, with a message that says when."""
    if event.status == EventStatus.CANCELLED:
        raise ConflictError("This event was cancelled, so its tickets can't be checked in.")
    if event.status != EventStatus.PUBLISHED:
        raise ConflictError("This event isn't published, so it has no tickets to check in.")
    if now < opens_at(event):
        raise ConflictError(
            f"Check-in opens {event_when(opens_at(event), event.timezone)}, "
            "12 hours before the event starts."
        )
    if now > closes_at(event):
        raise ConflictError(
            f"Check-in closed {event_when(closes_at(event), event.timezone)}, "
            "6 hours after the event ended."
        )


# --- Scanning -----------------------------------------------------------------------------


@dataclass(frozen=True)
class ScannedTicket:
    id: uuid.UUID
    code: str  # XXXX-XXXX
    tier_name: str


@dataclass(frozen=True)
class Scan:
    result: ScanResult
    ticket: ScannedTicket | None = None
    first_name: str | None = None  # valid only
    checked_in_at: datetime | None = None  # already used: when
    checked_in_by: str | None = None  # already used: the staff member's display name
    void_reason: str | None = None


def _first_name(name: str | None) -> str:
    return name.split()[0] if name and name.split() else ""


def _log(
    db: AsyncSession,
    event: ScanEvent,
    result: ScanResult,
    *,
    user_id: uuid.UUID,
    now: datetime,
    ticket_id: uuid.UUID | None = None,
) -> None:
    db.add(
        TicketCheckin(
            event_id=event.id,
            ticket_id=ticket_id,
            scanned_by=user_id,
            result=result,
            created_at=now,
        )
    )


async def _finish(
    db: AsyncSession,
    event: ScanEvent,
    outcome: Scan,
    *,
    user_id: uuid.UUID,
    now: datetime,
    ticket_id: uuid.UUID | None = None,
) -> Scan:
    _log(db, event, outcome.result, user_id=user_id, now=now, ticket_id=ticket_id)
    await db.commit()
    return outcome


async def _find(
    db: AsyncSession, event: ScanEvent, token: str | None, code: str | None
) -> tuple[uuid.UUID | None, ScanResult | None]:
    """The ticket id this scan names, or the result that ends the scan early."""
    if token is not None:
        try:
            claims = signing.read_token(token.strip())
        except signing.InvalidToken:
            return None, ScanResult.INVALID
        if claims.event_id != event.id:
            return None, ScanResult.WRONG_EVENT
        return claims.ticket_id, None
    typed = codes.normalise(code or "")
    if not _CODE.match(typed):
        return None, ScanResult.INVALID
    row = (await db.execute(select(Ticket.id, Ticket.event_id).where(Ticket.code == typed))).first()
    if row is None:
        return None, ScanResult.INVALID
    if row.event_id != event.id:
        return None, ScanResult.WRONG_EVENT
    return row.id, None


async def scan(
    db: AsyncSession,
    event: ScanEvent,
    *,
    token: str | None,
    code: str | None,
    user_id: uuid.UUID,
    now: datetime,
) -> Scan:
    """Check one ticket in (the caller has checked access and the window). Commits."""
    ticket_id, early = await _find(db, event, token, code)
    if early is not None or ticket_id is None:
        return await _finish(db, event, Scan(early or ScanResult.INVALID), user_id=user_id, now=now)

    admitted = (
        await db.execute(
            update(Ticket)
            .where(
                Ticket.id == ticket_id,
                Ticket.event_id == event.id,
                Ticket.status == TicketStatus.VALID,
            )
            .values(status=TicketStatus.USED, checked_in_at=now, checked_in_by=user_id)
            .returning(Ticket.code, Ticket.tier_name, Ticket.user_id)
        )
    ).first()
    if admitted is not None:
        names = await names_for(db, [admitted.user_id])
        outcome = Scan(
            ScanResult.VALID,
            ticket=ScannedTicket(ticket_id, codes.display(admitted.code), admitted.tier_name),
            first_name=_first_name(names.get(admitted.user_id)),
        )
        return await _finish(db, event, outcome, user_id=user_id, now=now, ticket_id=ticket_id)

    # Nothing matched: say why, from the ticket as it is now.
    ticket = await db.scalar(
        select(Ticket).where(Ticket.id == ticket_id).execution_options(populate_existing=True)
    )
    if ticket is None:
        return await _finish(db, event, Scan(ScanResult.INVALID), user_id=user_id, now=now)
    if ticket.event_id != event.id:
        return await _finish(db, event, Scan(ScanResult.WRONG_EVENT), user_id=user_id, now=now)
    scanned = ScannedTicket(ticket.id, codes.display(ticket.code), ticket.tier_name)
    if ticket.status == TicketStatus.VOID:
        outcome = Scan(ScanResult.VOID, ticket=scanned, void_reason=ticket.void_reason)
    else:  # used
        by = await names_for(db, [ticket.checked_in_by] if ticket.checked_in_by else [])
        outcome = Scan(
            ScanResult.ALREADY_USED,
            ticket=scanned,
            checked_in_at=ticket.checked_in_at,
            checked_in_by=by.get(ticket.checked_in_by) if ticket.checked_in_by else None,
        )
    return await _finish(db, event, outcome, user_id=user_id, now=now, ticket_id=ticket.id)


async def undo(
    db: AsyncSession, event: ScanEvent, ticket_id: uuid.UUID, *, user_id: uuid.UUID, now: datetime
) -> None:
    """Put a checked-in ticket back to valid (a mistake at the door). Organisers and admins
    only; recorded in the scan log with who and when. Commits."""
    if event.role == ScanRole.STAFF:
        raise ForbiddenError("Only the organiser can undo a check-in.")
    undone = await db.scalar(
        update(Ticket)
        .where(
            Ticket.id == ticket_id,
            Ticket.event_id == event.id,
            Ticket.status == TicketStatus.USED,
        )
        .values(status=TicketStatus.VALID, checked_in_at=None, checked_in_by=None)
        .returning(Ticket.id)
    )
    if undone is None:
        exists = await db.scalar(
            select(Ticket.id).where(Ticket.id == ticket_id, Ticket.event_id == event.id)
        )
        if exists is None:
            raise NotFoundError("Ticket not found.")
        raise ConflictError("This ticket isn't checked in, so there's nothing to undo.")
    await _finish(db, event, Scan(ScanResult.UNDONE), user_id=user_id, now=now, ticket_id=ticket_id)


# --- Stats --------------------------------------------------------------------------------


@dataclass(frozen=True)
class TierCount:
    name: str
    checked_in: int
    total: int


@dataclass(frozen=True)
class RecentScan:
    at: datetime
    result: ScanResult
    code: str | None
    tier_name: str | None
    by: str | None


@dataclass(frozen=True)
class Stats:
    checked_in: int
    total: int  # tickets that can come in: valid + used (void ones don't count)
    tiers: list[TierCount]
    recent: list[RecentScan]


async def stats(db: AsyncSession, event: ScanEvent) -> Stats:
    counted = Ticket.status != TicketStatus.VOID
    rows = (
        await db.execute(
            select(
                Ticket.tier_name,
                func.count().filter(counted),
                func.count().filter(Ticket.status == TicketStatus.USED),
            )
            .where(Ticket.event_id == event.id)
            .group_by(Ticket.tier_name)
            .having(func.count().filter(counted) > 0)
            .order_by(Ticket.tier_name)
        )
    ).all()
    tiers = [TierCount(name=name, checked_in=used, total=total) for name, total, used in rows]

    recent_rows = (
        await db.execute(
            select(TicketCheckin, Ticket.code, Ticket.tier_name)
            .outerjoin(Ticket, Ticket.id == TicketCheckin.ticket_id)
            .where(TicketCheckin.event_id == event.id)
            .order_by(TicketCheckin.created_at.desc(), TicketCheckin.id.desc())
            .limit(RECENT_SCANS)
        )
    ).all()
    names = await names_for(db, {r[0].scanned_by for r in recent_rows if r[0].scanned_by})
    recent = [
        RecentScan(
            at=log.created_at,
            result=log.result,
            code=codes.display(code) if code else None,
            tier_name=tier_name,
            by=names.get(log.scanned_by) if log.scanned_by else None,
        )
        for log, code, tier_name in recent_rows
    ]
    return Stats(
        checked_in=sum(t.checked_in for t in tiers),
        total=sum(t.total for t in tiers),
        tiers=tiers,
        recent=recent,
    )
