"""Demo mode (D-077): keep the public demo site's sample events upcoming.

The worker runs `ensure_demo_events` daily and at startup; it does nothing unless
DEMO_MODE is on. It reuses the seed's event content (app/seed.py) but, unlike `make seed`,
it runs in production, and it only ever **adds** events:

- Visitors may hold tickets for any existing event, so an event is never changed or
  deleted. When every edition of a sample event has started, a new edition is created with
  a new slug (`<seed slug>-e<YYYYMMDD>`).
- Only the demo organiser's events are looked at; anyone else's are never touched.
- The demo organiser has no password, so nobody can log in as it (in production a password
  set earlier is removed). Nothing about passwords is printed or logged.
- A Postgres advisory lock held for the whole transaction makes overlapping runs (two
  workers, a restart) wait their turn, and the unique slug is a second guard, so running it
  twice or concurrently never creates duplicates.

Like the seed, this sits outside the modules because it composes identity and events.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.storage import Storage, get_storage
from app.modules.events import images
from app.modules.events.models import Event, EventStatus, TicketTier
from app.modules.identity import service as identity_service
from app.seed import (
    DEMO_EMAIL,
    DEMO_NAME,
    DEMO_ORGANISER_NAME,
    EVENTS,
    EventSpec,
    draw_cover,
    local_moment,
)

logger = logging.getLogger(__name__)

# Any fixed number; it names the lock for this job only.
LOCK_KEY = 7_302_026_120


def published_specs() -> tuple[EventSpec, ...]:
    return tuple(s for s in EVENTS if s.status == EventStatus.PUBLISHED)


def edition_slug(spec: EventSpec, starts_at: datetime) -> str:
    return f"{spec.slug}-e{starts_at:%Y%m%d}"


async def _has_upcoming_edition(
    db: AsyncSession, organiser_id: object, spec: EventSpec, now: datetime
) -> bool:
    found = await db.scalar(
        select(Event.id)
        .where(
            Event.organiser_id == organiser_id,
            Event.status == EventStatus.PUBLISHED,
            Event.starts_at > now,
            or_(Event.slug == spec.slug, Event.slug.like(f"{spec.slug}-e%")),
        )
        .limit(1)
    )
    return found is not None


def _new_edition(spec: EventSpec, organiser_id: object, now: datetime) -> Event:
    starts = local_moment(spec, spec.days_ahead, *spec.start)
    return Event(
        slug=edition_slug(spec, starts),
        organiser_id=organiser_id,
        title=spec.title,
        category=spec.category,
        description=spec.description,
        venue_name=spec.venue_name,
        venue_address=spec.venue_address,
        city=spec.city,
        timezone=spec.timezone,
        starts_at=starts,
        ends_at=starts + timedelta(hours=spec.hours),
        capacity=spec.capacity,
        status=EventStatus.PUBLISHED,
        published_at=now,
        tiers=[
            TicketTier(
                name=t.name,
                description=t.description,
                price_paise=t.price_rupees * 100,
                quantity=t.quantity,
                sort_order=order,
                sale_starts_at=(
                    local_moment(spec, t.sale_opens_in_days, 10, 0)
                    if t.sale_opens_in_days is not None
                    else None
                ),
            )
            for order, t in enumerate(spec.tiers)
        ],
    )


async def _free_slug(db: AsyncSession, base: str) -> str | None:
    """`base`, or `base-2` ... `base-9` if taken (an edition that ended on the day it was
    replaced). Existing slugs, anyone's, are never reused."""
    for candidate in [base, *(f"{base}-{n}" for n in range(2, 10))]:
        if await db.scalar(select(Event.id).where(Event.slug == candidate)) is None:
            return candidate
    return None


async def ensure_demo_events(*, now: datetime, storage: Storage | None = None) -> int:
    """Make sure every published sample event has an upcoming edition. Returns how many
    editions were created (0 when DEMO_MODE is off)."""
    settings = get_settings()
    if not settings.demo_mode:
        return 0
    storage = storage or get_storage()
    created = 0
    async with SessionLocal() as db:
        # Held until this transaction ends: a concurrent run waits here, then finds the
        # editions this one created.
        await db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": LOCK_KEY})
        organiser = await identity_service.ensure_passwordless_organiser(
            db,
            email=DEMO_EMAIL,
            name=DEMO_NAME,
            organiser_name=DEMO_ORGANISER_NAME,
            strip_password=settings.app_env == "production",
        )
        for spec in published_specs():
            if await _has_upcoming_edition(db, organiser.id, spec, now):
                continue
            event = _new_edition(spec, organiser.id, now)
            slug = await _free_slug(db, event.slug)
            if slug is None:
                logger.warning("demo: no free slug for %s today", spec.slug)
                continue
            event.slug = slug
            db.add(event)
            await db.flush()
            if spec.cover:
                key = f"covers/{event.id}/demo.webp"
                await storage.save(key, images.process_cover(draw_cover(*spec.cover)), "image/webp")
                event.cover_image_key = key
            created += 1
            logger.info("demo: created %s", event.slug)
        await db.commit()
    return created
