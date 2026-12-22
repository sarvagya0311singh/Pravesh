"""Demo mode (Milestone 12, D-077): GET /api/site, and the job that keeps the demo events
upcoming without ever changing or deleting an existing event."""

import asyncio
import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from app import demo, seed
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.events.models import Event, EventStatus
from app.modules.identity.models import User
from app.modules.tickets.models import Ticket
from tests.conftest import ClientFactory
from tests.test_booking import make_event, make_users
from tests.test_event_emails import buy

PUBLISHED_SPECS = [s for s in seed.EVENTS if s.status == EventStatus.PUBLISHED]


@pytest.fixture
def demo_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "demo_mode", True)


async def run(now: datetime | None = None) -> int:
    return await demo.ensure_demo_events(now=now or datetime.now(UTC))


async def demo_events() -> list[Event]:
    async with SessionLocal() as db:
        organiser = await db.scalar(select(User).where(User.email == seed.DEMO_EMAIL))
        if organiser is None:
            return []
        return list(
            (
                await db.scalars(
                    select(Event).where(Event.organiser_id == organiser.id).order_by(Event.slug)
                )
            ).all()
        )


def snapshot(event: Event) -> dict[str, Any]:
    return {
        c: getattr(event, c)
        for c in (
            "slug",
            "title",
            "status",
            "starts_at",
            "ends_at",
            "venue_name",
            "capacity",
            "cover_image_key",
            "updated_at",
        )
    }


# --- The site settings the frontend reads at runtime --------------------------------------


async def test_the_site_endpoint_reports_demo_mode(
    make_client: ClientFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    anon: AsyncClient = await make_client("anon")
    assert (await anon.get("/api/site")).json() == {"demo_mode": False}
    monkeypatch.setattr(get_settings(), "demo_mode", True)
    assert (await anon.get("/api/site")).json() == {"demo_mode": True}


# --- The demo events job ------------------------------------------------------------------


async def test_nothing_happens_when_demo_mode_is_off() -> None:
    assert await run() == 0
    async with SessionLocal() as db:
        assert await db.scalar(select(func.count()).select_from(Event)) == 0
        assert await db.scalar(select(func.count()).select_from(User)) == 0


async def test_it_creates_five_upcoming_events_and_an_organiser_without_a_password(
    demo_on: None, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    assert await run() == len(PUBLISHED_SPECS) == 5

    events = await demo_events()
    now = datetime.now(UTC)
    assert len(events) == 5
    assert all(e.status == EventStatus.PUBLISHED and e.starts_at > now for e in events)
    with_cover = sum(1 for s in PUBLISHED_SPECS if s.cover)
    assert sum(1 for e in events if e.cover_image_key) == with_cover
    async with SessionLocal() as db:
        organiser = await db.scalar(select(User).where(User.email == seed.DEMO_EMAIL))
    assert organiser is not None and organiser.password_hash is None
    assert "password" not in caplog.text.lower()


async def test_running_again_or_at_the_same_time_adds_no_duplicates(demo_on: None) -> None:
    results = await asyncio.gather(run(), run(), run())
    assert sum(results) == 5
    assert await run() == 0
    assert len(await demo_events()) == 5


async def test_a_passed_event_gets_a_new_edition_and_stays_unchanged(demo_on: None) -> None:
    await run()
    first = (await demo_events())[0]
    ended = datetime.now(UTC) - timedelta(days=1)
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == first.id)
            .values(starts_at=ended - timedelta(hours=2), ends_at=ended)
        )
        await db.commit()
    existing = await demo_events()
    (before,) = [e for e in existing if e.id == first.id]

    assert await run() == 1

    events = await demo_events()
    assert len(events) == 6
    (after,) = [e for e in events if e.id == first.id]
    assert snapshot(after) == snapshot(before)  # never changed
    (new,) = [e for e in events if e.id not in {x.id for x in existing}]
    assert new.slug != first.slug
    assert new.title == first.title
    assert new.starts_at > datetime.now(UTC)


async def test_an_event_with_tickets_is_never_touched(demo_on: None) -> None:
    await run()
    event = (await demo_events())[0]
    async with SessionLocal() as db:
        loaded = await db.scalar(select(Event).where(Event.id == event.id))
        assert loaded is not None
        await db.refresh(loaded, ["tiers"])
        tier = loaded.tiers[0]
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer, 2)
    ended = datetime.now(UTC) - timedelta(hours=1)
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == event.id)
            .values(starts_at=ended - timedelta(hours=2), ends_at=ended)
        )
        await db.commit()
    (before,) = [e for e in await demo_events() if e.id == event.id]

    await run()

    (after,) = [e for e in await demo_events() if e.id == event.id]
    assert snapshot(after) == snapshot(before)
    async with SessionLocal() as db:
        tickets = await db.scalar(
            select(func.count()).select_from(Ticket).where(Ticket.event_id == event.id)
        )
    assert tickets == 2


async def test_other_organisers_events_are_never_touched(demo_on: None) -> None:
    # Someone else's event that even looks like a demo edition.
    other, _ = await make_event(tiers=[{"quantity": 5}])
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == other.id)
            .values(slug=f"{PUBLISHED_SPECS[0].slug}-e20990101")
        )
        await db.commit()
        before = await db.scalar(select(Event).where(Event.id == other.id))
    assert before is not None

    assert await run() == 5

    async with SessionLocal() as db:
        after = await db.scalar(select(Event).where(Event.id == other.id))
    assert after is not None and snapshot(after) == snapshot(before)
    assert after.organiser_id == other.organiser_id


async def test_in_production_the_demo_organiser_has_no_usable_password(
    demo_on: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    async with SessionLocal() as db:
        db.add(
            User(
                id=uuid.uuid7(),
                email=seed.DEMO_EMAIL,
                name="Demo",
                role="organiser",
                organiser_name="Demo",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQ$abc",
            )
        )
        await db.commit()
    monkeypatch.setattr(get_settings(), "app_env", "production")

    await run()

    async with SessionLocal() as db:
        organiser = await db.scalar(select(User).where(User.email == seed.DEMO_EMAIL))
    assert organiser is not None and organiser.password_hash is None


def test_make_seed_still_refuses_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    with pytest.raises(SystemExit):
        asyncio.run(seed.seed())
