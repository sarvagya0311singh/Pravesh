"""Development demo data (D-032): `make seed`.

    uv run python -m app.seed

Every venue and street address is invented (D-079); only the cities are real.

Creates (or refreshes) a demo organiser and a handful of events: five published events in
different cities and categories over the next weeks, one draft and one cancelled event.
Running it again updates the same rows instead of adding more, moves the dates forward so
the events stay upcoming, and prints a fresh password for the demo organiser.

This sits outside the modules because it composes two of them (identity and events), the
same way app/main.py does. It refuses to run when APP_ENV=production.
"""

import asyncio
import io
import secrets
import sys
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.storage import Storage, get_storage
from app.modules.events import images
from app.modules.events.models import Category, Event, EventStatus, TicketTier
from app.modules.events.timeutil import now_utc, to_utc
from app.modules.identity import service as identity_service

DEMO_EMAIL = "demo-organiser@example.com"
DEMO_NAME = "Demo Organiser"
DEMO_ORGANISER_NAME = "Pravesh Demo Presents"


@dataclass(frozen=True)
class TierSpec:
    name: str
    price_rupees: int
    quantity: int
    description: str = ""
    sale_opens_in_days: int | None = None  # a tier that goes on sale later


@dataclass(frozen=True)
class EventSpec:
    slug: str  # fixed, so a re-run finds the same event
    title: str
    category: Category
    city: str
    venue_name: str
    venue_address: str
    description: str
    days_ahead: int
    start: tuple[int, int]  # local hour, minute
    hours: int
    capacity: int
    tiers: tuple[TierSpec, ...]
    status: EventStatus = EventStatus.PUBLISHED
    timezone: str = "Asia/Kolkata"
    cover: tuple[str, str] | None = None  # (background, accent) hex colours for a drawn cover


EVENTS: tuple[EventSpec, ...] = (
    EventSpec(
        slug="demo-sufi-nights-at-the-fort",
        title="Sufi Nights at the Fort",
        category=Category.CONCERT,
        city="Jodhpur",
        venue_name="Moonlit Ramparts Amphitheatre",
        venue_address="Lantern Hill Road",
        description=(
            "An evening of qawwali under the open sky, with the city lights below.\n\n"
            "Gates open at 6:30 PM. Seating is on durries with cushions; chairs are "
            "available for anyone who needs one."
        ),
        days_ahead=9,
        start=(19, 30),
        hours=3,
        capacity=600,
        tiers=(
            TierSpec("General", 1499, 400, "Floor seating, enter from the east gate"),
            TierSpec("Front rows", 3999, 150, "First five rows, closest to the stage"),
            TierSpec(
                "Patron",
                7999,
                50,
                "Front-row chairs and a dinner after the show",
                sale_opens_in_days=3,
            ),
        ),
        cover=("#2B1A0E", "#D4A853"),
    ),
    EventSpec(
        slug="demo-stand-up-sunday-mumbai",
        title="Stand-up Sunday",
        category=Category.COMEDY,
        city="Mumbai",
        venue_name="The Chuckle Cellar",
        venue_address="Basement, 7 Pun Street",
        description=(
            "Five comics trying out new material on a small stage. Expect rough edges and "
            "big laughs.\n\nAges 18 and above. Phones stay in your pocket during the sets."
        ),
        days_ahead=5,
        start=(20, 0),
        hours=2,
        capacity=180,
        tiers=(
            TierSpec("Standard", 499, 150),
            TierSpec("Couch", 899, 30, "Sofa seats at the front"),
        ),
    ),
    EventSpec(
        slug="demo-chai-and-chords-bengaluru",
        title="Chai and Chords: an Acoustic Evening",
        category=Category.CONCERT,
        city="Bengaluru",
        venue_name="Neem Tree Courtyard",
        venue_address="22 Filter Coffee Lane",
        description=(
            "Three singer-songwriters, one courtyard, and unlimited cutting chai. "
            "An unplugged evening of original songs in Kannada, Hindi and English."
        ),
        days_ahead=16,
        start=(18, 0),
        hours=3,
        capacity=250,
        tiers=(
            TierSpec("Early bird", 599, 80, "The first 80 tickets"),
            TierSpec("Regular", 799, 170),
        ),
        cover=("#13221F", "#F6D58A"),
    ),
    EventSpec(
        slug="demo-pottery-for-beginners-pune",
        title="Pottery for Beginners",
        category=Category.WORKSHOP,
        city="Pune",
        venue_name="Red Earth Pottery Loft",
        venue_address="Lane 9, Kiln Street",
        description=(
            "A three-hour introduction to the wheel. You'll throw two pieces, and we glaze "
            "and fire them for you to collect a week later.\n\nAll materials and aprons "
            "are provided. Wear clothes you don't mind getting muddy."
        ),
        days_ahead=12,
        start=(10, 30),
        hours=3,
        capacity=16,
        tiers=(
            TierSpec("Single seat", 2499, 12),
            TierSpec("Pair at one wheel", 4499, 4, "Two people sharing a wheel"),
        ),
    ),
    EventSpec(
        slug="demo-hamlet-in-hindustani-delhi",
        title="Hamlet, in Hindustani",
        category=Category.THEATRE,
        city="New Delhi",
        venue_name="Peacock Feather Theatre",
        venue_address="3 Inkpot Marg",
        description=(
            "Shakespeare's tragedy, retold in Hindustani verse by a twelve-actor ensemble. "
            "Runs 2 hours 40 minutes with one interval."
        ),
        days_ahead=23,
        start=(19, 0),
        hours=3,
        capacity=600,
        tiers=(
            TierSpec("Balcony", 600, 200),
            TierSpec("Stalls", 1200, 350),
            TierSpec("Front stalls", 2000, 50),
        ),
    ),
    EventSpec(
        slug="demo-indie-film-weekend-kochi",
        title="Indie Film Weekend",
        category=Category.FESTIVAL,
        city="Kochi",
        venue_name="Monsoon Reel Cafe",
        venue_address="Spice Wharf Street",
        description="Short films from first-time directors. Still being planned.",
        days_ahead=40,
        start=(11, 0),
        hours=8,
        capacity=120,
        tiers=(TierSpec("Day pass", 350, 120),),
        status=EventStatus.DRAFT,
    ),
    EventSpec(
        slug="demo-monsoon-jazz-night-goa",
        title="Monsoon Jazz Night",
        category=Category.CONCERT,
        city="Goa",
        venue_name="Sandpiper Beach Stage",
        venue_address="Driftwood Shack Road",
        description="A jazz quartet on the beach stage. Called off because of the weather.",
        days_ahead=19,
        start=(20, 30),
        hours=3,
        capacity=300,
        tiers=(TierSpec("General", 999, 300),),
        status=EventStatus.CANCELLED,
    ),
)


def draw_cover(background: str, accent: str) -> bytes:
    """A flat geometric poster (a low sun over layered hills), so the demo shows the cover
    hero without shipping photos. It goes through the normal upload pipeline (D-028b)."""
    img = Image.new("RGB", (1600, 900), background)
    draw = ImageDraw.Draw(img)
    draw.ellipse((980, 160, 1360, 540), fill=accent)
    draw.polygon([(0, 620), (420, 430), (860, 640), (0, 900)], fill="#0E0D0B")
    draw.polygon([(520, 900), (1080, 520), (1600, 700), (1600, 900)], fill="#1A1815")
    draw.polygon([(0, 760), (700, 600), (1600, 820), (1600, 900), (0, 900)], fill="#24211D")
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


def local_moment(spec: EventSpec, days: int, hour: int, minute: int) -> datetime:
    day = datetime.now(ZoneInfo(spec.timezone)).date() + timedelta(days=days)
    return to_utc(datetime(day.year, day.month, day.day, hour, minute), spec.timezone)


async def _upsert_event(
    db: AsyncSession, storage: Storage, organiser_id: uuid.UUID, spec: EventSpec
) -> bool:
    """Create or refresh one demo event. Returns True when it was created."""
    event = await db.scalar(
        select(Event).where(Event.slug == spec.slug).options(selectinload(Event.tiers))
    )
    created = event is None
    starts = local_moment(spec, spec.days_ahead, *spec.start)
    if event is None:
        event = Event(slug=spec.slug, organiser_id=organiser_id, tiers=[])
        db.add(event)
    elif event.organiser_id != organiser_id:
        sys.exit(f"The slug {spec.slug} belongs to someone else's event. Nothing was changed.")
    event.title = spec.title
    event.category = spec.category
    event.description = spec.description
    event.venue_name = spec.venue_name
    event.venue_address = spec.venue_address
    event.city = spec.city
    event.timezone = spec.timezone
    event.starts_at = starts
    event.ends_at = starts + timedelta(hours=spec.hours)
    event.capacity = spec.capacity
    event.status = spec.status
    now = now_utc()
    event.published_at = now if spec.status != EventStatus.DRAFT else None
    event.cancelled_at = now if spec.status == EventStatus.CANCELLED else None

    # Tiers are matched by name, so their ids stay the same across runs.
    by_name = {t.name: t for t in event.tiers}
    for order, tier_spec in enumerate(spec.tiers):
        tier = by_name.get(tier_spec.name)
        if tier is None:
            tier = TicketTier(name=tier_spec.name)
            event.tiers.append(tier)
        tier.description = tier_spec.description
        tier.price_paise = tier_spec.price_rupees * 100
        tier.quantity = tier_spec.quantity
        tier.sort_order = order
        tier.sale_ends_at = None
        tier.sale_starts_at = (
            local_moment(spec, tier_spec.sale_opens_in_days, 10, 0)
            if tier_spec.sale_opens_in_days is not None
            else None
        )
    await db.commit()

    if spec.cover:
        # Same key every run: the file is simply rewritten.
        key = f"covers/{event.id}/demo.webp"
        await storage.save(key, images.process_cover(draw_cover(*spec.cover)), "image/webp")
        if event.cover_image_key != key:
            event.cover_image_key = key
            await db.commit()
    return created


async def seed(storage: Storage | None = None) -> tuple[str, int, int]:
    """Create or refresh the demo data. Returns (password, events created, events updated)."""
    if get_settings().app_env == "production":
        sys.exit("make seed only runs in development. APP_ENV is production, so nothing ran.")
    storage = storage or get_storage()
    password = secrets.token_urlsafe(12)
    async with SessionLocal() as db:
        organiser, _ = await identity_service.upsert_organiser(
            db,
            email=DEMO_EMAIL,
            name=DEMO_NAME,
            organiser_name=DEMO_ORGANISER_NAME,
            password=password,
        )
        created = 0
        for spec in EVENTS:
            created += await _upsert_event(db, storage, organiser.id, spec)
    return password, created, len(EVENTS) - created


async def _main() -> None:
    password, created, updated = await seed()
    await engine.dispose()
    print(f"Demo data ready: {created} events created, {updated} refreshed.")
    print()
    print(f"  Demo organiser: {DEMO_EMAIL}")
    print(f"  Password:       {password}")
    print()
    print("The password is new on every run. Log in at /login, then open /organiser.")


if __name__ == "__main__":
    asyncio.run(_main())
