"""Check-in staff per event (Milestone 8, D-054), and who may scan an event.

- Organisers invite people by email. The invite email carries a one-time link (only its
  SHA-256 hash is stored) that works for 7 days. Accepting needs a login with the invited
  address, then adds the user to `event_staff`.
- `scan_access` and `scannable_events` are public: the tickets module's check-in API asks
  them who may scan. The organiser, admins and the event's staff may; staff get nothing
  else of the organiser area.

Names and emails come from identity's public functions; this module never reads its tables.
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, ForbiddenError, NotFoundError
from app.modules import notify
from app.modules.events.models import Event, EventStaff, EventStatus, StaffInvite
from app.modules.events.timeutil import event_when
from app.modules.identity import emails_for

INVITE_LIFETIME = timedelta(days=7)
BAD_INVITE = "This invite has expired or was already used. Ask the organiser for a new one."


class ScanRole(StrEnum):
    ORGANISER = "organiser"
    ADMIN = "admin"
    STAFF = "staff"


@dataclass(frozen=True)
class ScanEvent:
    """An event as the scanner sees it, with the caller's role at its door."""

    id: uuid.UUID
    title: str
    status: EventStatus
    starts_at: datetime
    ends_at: datetime
    timezone: str
    venue_name: str
    city: str
    role: ScanRole


def _scan_event(event: Event, role: ScanRole) -> ScanEvent:
    return ScanEvent(
        id=event.id,
        title=event.title,
        status=event.status,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        timezone=event.timezone,
        venue_name=event.venue_name,
        city=event.city,
        role=role,
    )


# --- Who may scan (public, for the tickets module) ---------------------------------------


async def scan_access(
    db: AsyncSession, event_id: uuid.UUID, *, user_id: uuid.UUID, is_admin: bool
) -> ScanEvent | None:
    """The event if this user may scan it, else None (callers answer 404, so ids can't be
    probed). The staff check reads the current row, so removed staff lose access at once."""
    event = await db.scalar(select(Event).where(Event.id == event_id))
    if event is None:
        return None
    if event.organiser_id == user_id:
        return _scan_event(event, ScanRole.ORGANISER)
    if is_admin:
        return _scan_event(event, ScanRole.ADMIN)
    staffed = await db.scalar(
        select(EventStaff.id).where(EventStaff.event_id == event_id, EventStaff.user_id == user_id)
    )
    return _scan_event(event, ScanRole.STAFF) if staffed else None


async def scannable_events(
    db: AsyncSession, *, user_id: uuid.UUID, ends_after: datetime
) -> list[ScanEvent]:
    """Published events this user organises or staffs that end after `ends_after`, soonest
    first. (Admins can scan any event, but the list shows only their own and staffed ones.)"""
    staffed = select(EventStaff.event_id).where(EventStaff.user_id == user_id)
    rows = await db.scalars(
        select(Event)
        .where(
            Event.status == EventStatus.PUBLISHED,
            Event.ends_at > ends_after,
            (Event.organiser_id == user_id) | Event.id.in_(staffed),
        )
        .order_by(Event.starts_at, Event.id)
    )
    return [
        _scan_event(e, ScanRole.ORGANISER if e.organiser_id == user_id else ScanRole.STAFF)
        for e in rows
    ]


# --- Managing staff (the event's organiser) ----------------------------------------------


@dataclass(frozen=True)
class StaffMember:
    user_id: uuid.UUID
    name: str
    email: str
    added_at: datetime


async def list_staff(db: AsyncSession, event: Event) -> tuple[list[StaffMember], list[StaffInvite]]:
    """Current staff (oldest first) and invites not yet accepted (newest first)."""
    staff = (
        await db.scalars(
            select(EventStaff)
            .where(EventStaff.event_id == event.id)
            .order_by(EventStaff.created_at, EventStaff.id)
        )
    ).all()
    contacts = await emails_for(db, (s.user_id for s in staff))
    members = [
        StaffMember(
            user_id=s.user_id,
            name=contacts[s.user_id].name,
            email=contacts[s.user_id].email,
            added_at=s.created_at,
        )
        for s in staff
        if s.user_id in contacts
    ]
    invites = (
        await db.scalars(
            select(StaffInvite)
            .where(StaffInvite.event_id == event.id, StaffInvite.accepted_at.is_(None))
            .order_by(StaffInvite.created_at.desc(), StaffInvite.id.desc())
        )
    ).all()
    return members, list(invites)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def invite_staff(
    db: AsyncSession,
    event: Event,
    *,
    email: str,
    inviter_id: uuid.UUID,
    inviter_email: str,
    organiser_name: str,
    now: datetime,
) -> StaffInvite:
    """Invite `email` to the event's check-in staff and queue the email, then commit (the
    caller then calls notify.send_soon). Inviting the same address again replaces the
    pending invite, so only the newest link works."""
    email = email.strip().lower()
    if event.status == EventStatus.CANCELLED:
        raise ConflictError("This event is cancelled, so it doesn't need check-in staff.")
    if email == inviter_email.lower():
        raise ConflictError("That's you: as the organiser you can already scan this event.")
    members, _ = await list_staff(db, event)
    if any(m.email == email for m in members):
        raise ConflictError("They're already on the check-in staff for this event.")

    await db.execute(
        delete(StaffInvite).where(
            StaffInvite.event_id == event.id,
            StaffInvite.email == email,
            StaffInvite.accepted_at.is_(None),
        )
    )
    token = secrets.token_urlsafe(32)
    invite = StaffInvite(
        event_id=event.id,
        email=email,
        token_hash=_hash(token),
        invited_by=inviter_id,
        created_at=now,
        expires_at=now + INVITE_LIFETIME,
    )
    db.add(invite)
    await db.flush()
    link = f"{get_settings().frontend_url.rstrip('/')}/staff/accept?token={token}"
    await notify.queue(
        db,
        notify.NotificationKind.STAFF_INVITE,
        to_email=email,
        ref_id=invite.id,
        payload={
            "link": link,
            "organiser_name": organiser_name,
            "event_title": event.title,
            "event_when": event_when(event.starts_at, event.timezone),
            "venue": f"{event.venue_name}, {event.city}",
        },
    )
    await db.commit()
    await db.refresh(invite)
    return invite


async def remove_staff(db: AsyncSession, event: Event, user_id: uuid.UUID) -> None:
    gone = await db.scalar(
        delete(EventStaff)
        .where(EventStaff.event_id == event.id, EventStaff.user_id == user_id)
        .returning(EventStaff.id)
    )
    if gone is None:
        raise NotFoundError("They aren't on this event's check-in staff.")
    await db.commit()


async def cancel_invite(db: AsyncSession, event: Event, invite_id: uuid.UUID) -> None:
    gone = await db.scalar(
        delete(StaffInvite)
        .where(
            StaffInvite.id == invite_id,
            StaffInvite.event_id == event.id,
            StaffInvite.accepted_at.is_(None),
        )
        .returning(StaffInvite.id)
    )
    if gone is None:
        raise NotFoundError("Invite not found.")
    await db.commit()


# --- Accepting (the invited person) ------------------------------------------------------


def _mask(email: str) -> str:
    """d***@example.com: enough to recognise your own address, not to read someone else's."""
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


@dataclass(frozen=True)
class Accepted:
    event_id: uuid.UUID
    event_title: str


async def accept_invite(
    db: AsyncSession, token: str, *, user_id: uuid.UUID, user_email: str, now: datetime
) -> Accepted:
    """Use an invite link: once, before it expires, and only from an account with the
    invited address. The conditional UPDATE makes two tabs accepting at once use it once."""
    invite = await db.scalar(select(StaffInvite).where(StaffInvite.token_hash == _hash(token)))
    if invite is None or invite.accepted_at is not None or invite.expires_at <= now:
        raise BadRequestError(BAD_INVITE)
    if invite.email != user_email.lower():
        raise ForbiddenError(
            f"This invite was sent to a different email address ({_mask(invite.email)}). "
            "Log in with that address to accept it."
        )
    used = await db.scalar(
        update(StaffInvite)
        .where(
            StaffInvite.id == invite.id,
            StaffInvite.accepted_at.is_(None),
            StaffInvite.expires_at > now,
        )
        .values(accepted_at=now)
        .returning(StaffInvite.event_id)
    )
    if used is None:
        raise BadRequestError(BAD_INVITE)
    await db.execute(
        insert(EventStaff)
        .values(event_id=used, user_id=user_id, added_by=invite.invited_by)
        .on_conflict_do_nothing(index_elements=[EventStaff.event_id, EventStaff.user_id])
    )
    title = await db.scalar(select(Event.title).where(Event.id == used))
    await db.commit()
    return Accepted(event_id=used, event_title=title or "")
