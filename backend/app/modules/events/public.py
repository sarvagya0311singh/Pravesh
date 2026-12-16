"""Public catalogue queries (D-031): what anyone can see without logging in.

Only published events are listed, and only until they end. An event page (by slug) is shown
for published and cancelled events; a draft only to its owner or an admin (preview).
"""

import base64
import binascii
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import ColumnElement, Date, Select, cast, func, or_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.errors import NotFoundError, RuleError
from app.modules.events.models import Category, Event, EventStatus, TicketTier
from app.modules.events.service import NOT_FOUND, Actor

PAGE_SIZE = 20
SEARCH_MAX = 100
BAD_CURSOR = "That page of results is out of date. Start again from the first page."


class SaleState(StrEnum):
    ON_SALE = "on_sale"
    NOT_STARTED = "not_started"
    ENDED = "ended"
    SOLD_OUT = "sold_out"


def sale_state(tier: TicketTier, event: Event, now: datetime) -> SaleState:
    """A tier is on sale from `sale_starts_at` (or straight away) until `sale_ends_at`, or
    until the event starts when no end is set. Both edges are exact: on sale at the start
    instant, ended at the end instant. Nothing is on sale for a cancelled event. A tier on
    sale whose seats are all held or sold is sold out."""
    if event.status == EventStatus.CANCELLED:
        return SaleState.ENDED
    if tier.sale_starts_at is not None and now < tier.sale_starts_at:
        return SaleState.NOT_STARTED
    closes = tier.sale_ends_at or event.starts_at
    if now >= closes:
        return SaleState.ENDED
    if tier.quantity is not None and (tier.reserved_count or 0) >= tier.quantity:
        return SaleState.SOLD_OUT  # every seat is held or sold (D-035)
    return SaleState.ON_SALE


LOW_STOCK_COUNT = 10
LOW_STOCK_SHARE = 0.10


def remaining(tier: TicketTier) -> int:
    """Seats not held or sold (D-035)."""
    return max(tier.quantity - (tier.reserved_count or 0), 0)


def low_stock(tier: TicketTier) -> bool:
    """ "Only N left": 10 or fewer, or 10% or less of the tier (D-035)."""
    left = remaining(tier)
    return left > 0 and (left <= LOW_STOCK_COUNT or left <= tier.quantity * LOW_STOCK_SHARE)


def price_from(event: Event, now: datetime) -> int | None:
    """The lowest price among tiers on sale right now (the card's "From ₹499")."""
    prices = [t.price_paise for t in event.tiers if sale_state(t, event, now) == SaleState.ON_SALE]
    return min(prices) if prices else None


def next_sale_opens(event: Event, now: datetime) -> datetime | None:
    """When nothing is on sale yet: the earliest moment a tier goes on sale."""
    if price_from(event, now) is not None:
        return None
    starts = [
        t.sale_starts_at
        for t in event.tiers
        if t.sale_starts_at is not None and sale_state(t, event, now) == SaleState.NOT_STARTED
    ]
    return min(starts) if starts else None


# --- Listing ------------------------------------------------------------------------------


@dataclass(frozen=True)
class ListFilters:
    city: str | None = None
    category: Category | None = None
    date_from: date | None = None
    date_to: date | None = None
    q: str | None = None


def encode_cursor(event: Event) -> str:
    raw = f"{event.starts_at.isoformat()}|{event.id}".encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)).decode()
        starts, event_id = raw.split("|", 1)
        moment = datetime.fromisoformat(starts)
        if moment.tzinfo is None:
            raise ValueError("naive time")
        return moment, uuid.UUID(event_id)
    except (ValueError, binascii.Error, UnicodeDecodeError) as exc:
        raise RuleError(BAD_CURSOR) from exc


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _upcoming(now: datetime) -> Select[Event]:
    return select(Event).where(Event.status == EventStatus.PUBLISHED, Event.ends_at > now)


def _local_date() -> ColumnElement[date]:
    """The event's start date on its own calendar (8 PM IST on 24 Jan is "24 Jan")."""
    return cast(func.timezone(Event.timezone, Event.starts_at), Date)


async def list_upcoming(
    db: AsyncSession, filters: ListFilters, now: datetime, cursor: str | None = None
) -> tuple[list[Event], str | None]:
    """One page of upcoming published events, soonest first, and the cursor for the next
    page (None on the last page). Ordering by (starts_at, id) keeps pages stable."""
    stmt = _upcoming(now).options(selectinload(Event.tiers))
    if filters.city:
        stmt = stmt.where(func.lower(Event.city) == filters.city.strip().lower())
    if filters.category:
        stmt = stmt.where(Event.category == filters.category)
    local_date = _local_date()
    if filters.date_from:
        stmt = stmt.where(local_date >= filters.date_from)
    if filters.date_to:
        stmt = stmt.where(local_date <= filters.date_to)
    q = (filters.q or "").strip()
    if q:
        pattern = f"%{_escape_like(q[:SEARCH_MAX])}%"
        stmt = stmt.where(
            or_(
                Event.title.ilike(pattern, escape="\\"),
                Event.venue_name.ilike(pattern, escape="\\"),
            )
        )
    if cursor:
        after = decode_cursor(cursor)
        stmt = stmt.where(tuple_(Event.starts_at, Event.id) > tuple_(*after))
    stmt = stmt.order_by(Event.starts_at, Event.id).limit(PAGE_SIZE + 1)

    events = list((await db.scalars(stmt)).all())
    has_more = len(events) > PAGE_SIZE
    events = events[:PAGE_SIZE]
    return events, encode_cursor(events[-1]) if has_more and events else None


async def filter_options(db: AsyncSession, now: datetime) -> tuple[list[str], list[Category]]:
    """Cities and categories that have upcoming events (for the filter chips). Cities that
    differ only in case are one city; the busiest come first."""
    upcoming = _upcoming(now).subquery()
    city_rows = await db.execute(
        select(func.min(upcoming.c.city))
        .where(upcoming.c.city != "")
        .group_by(func.lower(upcoming.c.city))
        .order_by(func.count().desc(), func.min(upcoming.c.city))
    )
    present = set((await db.scalars(select(upcoming.c.category).distinct())).all())
    return [row[0] for row in city_rows], [c for c in Category if c in present]


# --- Event page ---------------------------------------------------------------------------


def can_preview(event: Event, viewer: Actor | None) -> bool:
    return viewer is not None and (viewer.is_admin or viewer.id == event.organiser_id)


async def get_by_slug(db: AsyncSession, slug: str, viewer: Actor | None) -> Event:
    """A published or cancelled event; a draft only for its owner or an admin. Anything
    else is 404, so drafts can't be discovered by guessing slugs."""
    event = await db.scalar(
        select(Event).where(Event.slug == slug).options(selectinload(Event.tiers))
    )
    if event is None:
        raise NotFoundError(NOT_FOUND)
    if event.status == EventStatus.DRAFT and not can_preview(event, viewer):
        raise NotFoundError(NOT_FOUND)
    return event
