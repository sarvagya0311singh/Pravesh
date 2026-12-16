"""Public catalogue API: /api/events/* (no login needed, D-031)."""

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.storage import Storage, get_storage
from app.modules.events import public
from app.modules.events.models import Category, Event, EventStatus
from app.modules.events.schemas import (
    PublicEvent,
    PublicEventCard,
    PublicEventPage,
    PublicFilters,
    PublicTier,
)
from app.modules.events.service import Actor
from app.modules.events.timeutil import now_utc, to_local
from app.modules.identity import OptionalUser, Role

router = APIRouter(prefix="/api/events", tags=["public events"])

Db = Annotated[AsyncSession, Depends(get_session)]
Store = Annotated[Storage, Depends(get_storage)]


def _cover(event: Event, storage: Storage) -> str | None:
    return storage.url(event.cover_image_key) if event.cover_image_key else None


def _card(event: Event, storage: Storage, now: datetime) -> PublicEventCard:
    return PublicEventCard(
        slug=event.slug,
        title=event.title,
        category=event.category,
        venue_name=event.venue_name,
        city=event.city,
        timezone=event.timezone,
        starts_at=event.starts_at,
        starts_at_local=to_local(event.starts_at, event.timezone),
        ends_at=event.ends_at,
        cover_url=_cover(event, storage),
        price_from_paise=public.price_from(event, now),
        sale_opens_at=public.next_sale_opens(event, now),
    )


@router.get("")
async def list_events(
    db: Db,
    storage: Store,
    city: Annotated[str | None, Query(max_length=80)] = None,
    category: Category | None = None,
    date_from: Annotated[date | None, Query(alias="from")] = None,
    date_to: Annotated[date | None, Query(alias="to")] = None,
    q: Annotated[str | None, Query(max_length=public.SEARCH_MAX)] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
) -> PublicEventPage:
    """Upcoming published events, soonest first, 20 per page. Dates are the event's own
    local dates; `q` searches the title and venue."""
    now = now_utc()
    filters = public.ListFilters(
        city=city, category=category, date_from=date_from, date_to=date_to, q=q
    )
    events, next_cursor = await public.list_upcoming(db, filters, now, cursor)
    return PublicEventPage(items=[_card(e, storage, now) for e in events], next_cursor=next_cursor)


@router.get("/filters")
async def filters(db: Db) -> PublicFilters:
    """Cities and categories that have upcoming events, for the filter chips."""
    cities, categories = await public.filter_options(db, now_utc())
    return PublicFilters(cities=cities, categories=categories)


@router.get("/{slug}")
async def get_event(slug: str, db: Db, storage: Store, viewer: OptionalUser) -> PublicEvent:
    actor = Actor(id=viewer.id, is_admin=viewer.role == Role.ADMIN) if viewer else None
    event = await public.get_by_slug(db, slug, actor)
    now = now_utc()
    tz = event.timezone
    return PublicEvent(
        slug=event.slug,
        title=event.title,
        category=event.category,
        description=event.description,
        venue_name=event.venue_name,
        venue_address=event.venue_address,
        city=event.city,
        timezone=tz,
        starts_at=event.starts_at,
        starts_at_local=to_local(event.starts_at, tz),
        ends_at=event.ends_at,
        ends_at_local=to_local(event.ends_at, tz),
        status=event.status,
        has_ended=event.ends_at <= now,
        is_preview=event.status == EventStatus.DRAFT,
        cover_url=_cover(event, storage),
        price_from_paise=public.price_from(event, now),
        tiers=[
            PublicTier(
                id=t.id,
                name=t.name,
                description=t.description,
                price_paise=t.price_paise,
                sale_state=public.sale_state(t, event, now).value,
                remaining=public.remaining(t),
                low_stock=public.low_stock(t),
                sale_starts_at=t.sale_starts_at,
                sale_starts_at_local=to_local(t.sale_starts_at, tz) if t.sale_starts_at else None,
                sale_ends_at=t.sale_ends_at,
                sale_ends_at_local=to_local(t.sale_ends_at, tz) if t.sale_ends_at else None,
            )
            for t in event.tiers
        ],
    )
