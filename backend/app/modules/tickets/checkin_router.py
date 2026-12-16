"""Check-in API (Milestone 8, D-055). Everyone here must be allowed to scan the event: its
organiser, an admin, or its check-in staff (D-054). Anyone else gets 404.

- GET  /api/checkin/events: the events I may scan, today and upcoming.
- GET  /api/checkin/{event_id}: one of them, with my role (the scanner's header).
- POST /api/checkin/{event_id}/scan: check a ticket in by QR token or short code.
- POST /api/checkin/{event_id}/tickets/{ticket_id}/undo: organisers and admins only.
- GET  /api/checkin/{event_id}/stats: checked in / total, per tier, the last 10 scans.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.db import get_session
from app.core.errors import NotFoundError
from app.modules.events.staff import ScanEvent, ScanRole, scan_access, scannable_events
from app.modules.events.timeutil import now_utc
from app.modules.identity import CurrentUser, Role, User
from app.modules.tickets import checkin
from app.modules.tickets.models import ScanResult

router = APIRouter(prefix="/api/checkin", tags=["check-in"])

Db = Annotated[AsyncSession, Depends(get_session)]

SCANS_PER_WINDOW = 20  # per user: a busy door manages ~1 a second; guessing codes needs far more
SCAN_WINDOW_SECONDS = 10


class ScanEventOut(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    venue_name: str
    city: str
    role: ScanRole
    can_undo: bool
    opens_at: datetime
    closes_at: datetime
    is_open: bool

    @classmethod
    def of(cls, event: ScanEvent, now: datetime) -> ScanEventOut:
        return cls(
            id=event.id,
            title=event.title,
            status=event.status.value,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            timezone=event.timezone,
            venue_name=event.venue_name,
            city=event.city,
            role=event.role,
            can_undo=event.role != ScanRole.STAFF,
            opens_at=checkin.opens_at(event),
            closes_at=checkin.closes_at(event),
            is_open=checkin.is_open(event, now),
        )


class ScanIn(BaseModel):
    """Exactly one of the QR text or the typed short code."""

    token: Annotated[str | None, Field(max_length=400)] = None
    code: Annotated[str | None, Field(max_length=40)] = None

    @model_validator(mode="after")
    def one_of(self) -> ScanIn:
        if (self.token is None) == (self.code is None):
            raise ValueError("Send either the QR code's text or the ticket code.")
        return self


class ScannedTicketOut(BaseModel):
    id: uuid.UUID
    code: str
    tier_name: str


class ScanOut(BaseModel):
    result: ScanResult
    ticket: ScannedTicketOut | None
    first_name: str | None
    checked_in_at: datetime | None
    checked_in_by: str | None
    void_reason: str | None


class UndoOut(BaseModel):
    ticket_id: uuid.UUID
    status: str


class TierCountOut(BaseModel):
    name: str
    checked_in: int
    total: int


class RecentScanOut(BaseModel):
    at: datetime
    result: ScanResult
    code: str | None
    tier_name: str | None
    by: str | None


class StatsOut(BaseModel):
    checked_in: int
    total: int
    tiers: list[TierCountOut]
    recent: list[RecentScanOut]


async def _event(db: AsyncSession, event_id: uuid.UUID, user: User) -> ScanEvent:
    event = await scan_access(db, event_id, user_id=user.id, is_admin=user.role == Role.ADMIN)
    if event is None:
        raise NotFoundError("Event not found.")
    return event


@router.get("/events")
async def my_scan_events(user: CurrentUser, db: Db) -> list[ScanEventOut]:
    now = now_utc()
    events = await scannable_events(db, user_id=user.id, ends_after=now - checkin.CLOSES_AFTER_END)
    return [ScanEventOut.of(e, now) for e in events]


@router.get("/{event_id}")
async def scan_event(event_id: uuid.UUID, user: CurrentUser, db: Db) -> ScanEventOut:
    return ScanEventOut.of(await _event(db, event_id, user), now_utc())


@router.post("/{event_id}/scan")
async def scan(event_id: uuid.UUID, body: ScanIn, user: CurrentUser, db: Db) -> ScanOut:
    key = f"scan:{user.id}"
    if await ratelimit.hit(key, SCAN_WINDOW_SECONDS) > SCANS_PER_WINDOW:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many scans in a few seconds. Wait a moment, then scan again.",
            headers={"Retry-After": str(await ratelimit.retry_after(key))},
        )
    event = await _event(db, event_id, user)
    now = now_utc()
    checkin.ensure_open(event, now)
    result = await checkin.scan(
        db, event, token=body.token, code=body.code, user_id=user.id, now=now
    )
    return ScanOut(
        result=result.result,
        ticket=ScannedTicketOut(**result.ticket.__dict__) if result.ticket else None,
        first_name=result.first_name,
        checked_in_at=result.checked_in_at,
        checked_in_by=result.checked_in_by,
        void_reason=result.void_reason,
    )


@router.post("/{event_id}/tickets/{ticket_id}/undo")
async def undo(event_id: uuid.UUID, ticket_id: uuid.UUID, user: CurrentUser, db: Db) -> UndoOut:
    event = await _event(db, event_id, user)
    await checkin.undo(db, event, ticket_id, user_id=user.id, now=now_utc())
    return UndoOut(ticket_id=ticket_id, status="valid")


@router.get("/{event_id}/stats")
async def stats(event_id: uuid.UUID, user: CurrentUser, db: Db) -> StatsOut:
    result = await checkin.stats(db, await _event(db, event_id, user))
    return StatsOut(
        checked_in=result.checked_in,
        total=result.total,
        tiers=[TierCountOut(**t.__dict__) for t in result.tiers],
        recent=[RecentScanOut(**r.__dict__) for r in result.recent],
    )
