"""Public read functions of the events module for the organiser dashboard and admin
(Milestone 9, D-059, D-063). Each is one SQL query; nothing is summed in Python that the
database can sum."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.events.models import Event, EventStatus, TicketTier


@dataclass(frozen=True)
class ReportEvent:
    id: uuid.UUID
    slug: str
    title: str
    status: EventStatus
    starts_at: datetime
    ends_at: datetime
    timezone: str
    organiser_id: uuid.UUID


def _report_event(e: Event) -> ReportEvent:
    return ReportEvent(
        id=e.id,
        slug=e.slug,
        title=e.title,
        status=e.status,
        starts_at=e.starts_at,
        ends_at=e.ends_at,
        timezone=e.timezone,
        organiser_id=e.organiser_id,
    )


async def organiser_event(
    db: AsyncSession, event_id: uuid.UUID, *, user_id: uuid.UUID, is_admin: bool
) -> ReportEvent | None:
    """The event if this user is its organiser or an admin (D-059), else None: callers
    answer 404, so ids can't be probed. Check-in staff never pass."""
    event = await db.scalar(select(Event).where(Event.id == event_id))
    if event is None or (event.organiser_id != user_id and not is_admin):
        return None
    return _report_event(event)


@dataclass(frozen=True)
class TierCounter:
    id: uuid.UUID
    name: str
    price_paise: int
    quantity: int
    sold: int
    held: int  # reserved by holds that aren't paid yet
    remaining: int


async def tier_counters(db: AsyncSession, event_id: uuid.UUID) -> list[TierCounter]:
    """Sold, held and remaining per tier, straight from the counters (D-035)."""
    rows = await db.execute(
        select(
            TicketTier.id,
            TicketTier.name,
            TicketTier.price_paise,
            TicketTier.quantity,
            TicketTier.sold_count,
            TicketTier.reserved_count - TicketTier.sold_count,
            func.greatest(TicketTier.quantity - TicketTier.reserved_count, 0),
        )
        .where(TicketTier.event_id == event_id)
        .order_by(TicketTier.sort_order, TicketTier.id)
    )
    return [TierCounter(*row) for row in rows]


@dataclass(frozen=True)
class OverviewEvent:
    id: uuid.UUID
    slug: str
    title: str
    status: EventStatus
    starts_at: datetime
    timezone: str
    sold: int
    capacity: int  # the sum of the tiers' quantities: what can actually be sold


async def overview_events(db: AsyncSession, organiser_id: uuid.UUID | None) -> list[OverviewEvent]:
    """An organiser's events (every event for None) with sold / capacity, soonest first."""
    stmt = (
        select(
            Event.id,
            Event.slug,
            Event.title,
            Event.status,
            Event.starts_at,
            Event.timezone,
            func.coalesce(func.sum(TicketTier.sold_count), 0),
            func.coalesce(func.sum(TicketTier.quantity), 0),
        )
        .outerjoin(TicketTier, TicketTier.event_id == Event.id)
        .group_by(Event.id)
        .order_by(Event.starts_at.desc(), Event.id)
    )
    if organiser_id is not None:
        stmt = stmt.where(Event.organiser_id == organiser_id)
    return [OverviewEvent(*row) for row in await db.execute(stmt)]


@dataclass(frozen=True)
class AdminEvent:
    id: uuid.UUID
    slug: str
    title: str
    status: EventStatus
    starts_at: datetime
    timezone: str
    city: str
    organiser_id: uuid.UUID


async def all_events(db: AsyncSession, *, limit: int = 500) -> list[AdminEvent]:
    """Every event, newest start first (admin, D-063)."""
    rows = await db.execute(
        select(
            Event.id,
            Event.slug,
            Event.title,
            Event.status,
            Event.starts_at,
            Event.timezone,
            Event.city,
            Event.organiser_id,
        )
        .order_by(Event.starts_at.desc(), Event.id)
        .limit(limit)
    )
    return [AdminEvent(*row) for row in rows]


async def event_titles(db: AsyncSession, ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    rows = await db.execute(select(Event.id, Event.title).where(Event.id.in_(ids)))
    return {event_id: title for event_id, title in rows}
