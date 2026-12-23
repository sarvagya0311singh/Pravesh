"""Demo data for `make screenshots` (Milestone 12), on the END-TO-END database only.

Run by e2e/screens/ through stack/cli.sh, while the e2e API is up:

    ./stack/cli.sh python ../e2e/stack/screens_data.py

It refuses to run unless APP_ENV=test (whose database name must end in _e2e or _test). It:
1. creates the demo events with the real demo-mode job (app/demo.py), plus one demo event
   "tonight". It stays days away and on sale until `screens_data.py tonight <id>` (run by the
   spec after the Discover shot) moves it to an evening show (6 PM to 10 PM) with check-in
   open, whatever time it runs, so the scanner can show "Valid";
2. gives the demo organiser a throwaway password (e2e only) so the tests can log in;
3. creates a few fictional buyers who pay through the real HTTP path, using the e2e fake
   Razorpay. Then it spreads the payment times over the last days, so the dashboard chart
   looks like real sales.
It prints JSON with what the screenshots need. Nothing here is real personal data, and
the tickets are signed with the e2e-only key, so their QR codes are useless in production.
"""

import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, os.getcwd())  # run from backend/

import httpx
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app import demo, seed
from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.modules.booking.models import Order, OrderStatus
from app.modules.events.models import Event
from app.modules.events.timeutil import now_utc, to_utc
from app.modules.identity import service as identity
from app.modules.identity.security import hash_password_async
from app.modules.tickets import checkin
from app.modules.tickets.models import Ticket

PASSWORD = "e2e only, not a real password"  # the e2e database is emptied on every run
BUYERS = [
    ("Asha Rao", "asha.rao@example.com"),
    ("Kabir Mehta", "kabir.mehta@example.com"),
    ("Meera Iyer", "meera.iyer@example.com"),
    ("Rohan Das", "rohan.das@example.com"),
    ("Zoya Khan", "zoya.khan@example.com"),
    ("Vikram Nair", "vikram.nair@example.com"),
]


TONIGHT_LENGTH = timedelta(hours=3)
EVENING_SLOTS = (
    (19, 30),
    (20, 0),
    (19, 0),
    (20, 30),
    (18, 30),
    (21, 0),
    (18, 0),
    (21, 30),
    (22, 0),
)
RUN_MARGIN = timedelta(minutes=20)  # the shots take a minute or two; leave room either side


def evening_start(now: datetime, timezone: str) -> datetime:
    """An evening start (6 PM to 10 PM local) for "tonight's" show, whatever the time of day the
    screenshots run, chosen so the check-in window (12 hours before the start until 6 hours after
    the end, tickets/checkin.py) is open now and the scanner shows "Valid". Earlier days' slots
    cover the small hours; a future start is preferred, then the nearest."""
    today = now.astimezone(ZoneInfo(timezone)).date()
    candidates = []
    for days in (0, -1, 1):
        day = today + timedelta(days=days)
        for hour, minute in EVENING_SLOTS:
            start = to_utc(datetime(day.year, day.month, day.day, hour, minute), timezone)
            if (
                start - checkin.OPENS_BEFORE_START + RUN_MARGIN
                <= now
                <= start + TONIGHT_LENGTH + checkin.CLOSES_AFTER_END - RUN_MARGIN
            ):
                candidates.append(start)
    if not candidates:
        raise SystemExit("No evening slot has check-in open right now; this shouldn't happen.")
    upcoming = [c for c in candidates if c > now + RUN_MARGIN]
    return min(upcoming) if upcoming else max(candidates)


async def setup_events() -> tuple[uuid.UUID, uuid.UUID]:
    """The demo events, and one more tonight. Returns (the dashboard event, tonight's)."""
    await demo.ensure_demo_events(now=now_utc())
    async with SessionLocal() as db:
        organiser = await identity.get_user_by_email(db, seed.DEMO_EMAIL)
        assert organiser is not None
        organiser.password_hash = await hash_password_async(PASSWORD)
        organiser.email_verified = True

        spec = next(s for s in demo.published_specs() if "stand-up" in s.slug)
        # Sold while it is still days away; moved to an evening slot after the sale (below).
        tonight = demo.new_edition(spec, organiser.id, now_utc())
        tonight.slug = f"{spec.slug}-tonight"
        for tier in tonight.tiers:
            tier.sale_starts_at = None
        db.add(tonight)

        for name, email in BUYERS:
            user = await identity.register(db, name=name, email=email, password=PASSWORD)
            user.email_verified = True
        await db.commit()

        main = await db.scalar(
            select(Event)
            .where(Event.organiser_id == organiser.id, Event.slug.like("demo-sufi%"))
            .order_by(Event.starts_at)
        )
        assert main is not None
        return main.id, tonight.id


def buy(api: str, origin: str, email: str, event: Event, quantity: int, tier_index: int) -> str:
    """One paid order through the real endpoints. Returns the order id."""
    with httpx.Client(base_url=api, headers={"Origin": origin}, timeout=20) as client:
        client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        tier_id = str(sorted(event.tiers, key=lambda t: t.sort_order)[tier_index].id)
        held = client.post(
            "/api/checkout/holds",
            json={"event_slug": event.slug, "items": [{"tier_id": tier_id, "quantity": quantity}]},
            headers={"Idempotency-Key": str(uuid.uuid4())},
        )
        assert held.status_code == 201, held.text
        order_id = held.json()["id"]
        pay = client.post(f"/api/orders/{order_id}/pay")
        pay.raise_for_status()
        paid = client.post(
            "/api/test/razorpay/checkout",
            json={"razorpay_order_id": pay.json()["razorpay_order_id"]},
        )
        paid.raise_for_status()
        client.post("/api/payments/verify", json=paid.json()).raise_for_status()
        return str(order_id)


async def main() -> None:
    settings = get_settings()
    if settings.app_env != "test" or not settings.demo_mode:
        sys.exit("screens_data.py runs only on the e2e stack (APP_ENV=test, DEMO_MODE=true).")
    api = f"http://127.0.0.1:{os.environ['E2E_API_PORT']}"
    origin = f"http://localhost:{os.environ['E2E_WEB_PORT']}"

    event_id, tonight_id = await setup_events()
    async with SessionLocal() as db:
        loaded = {
            e.id: e
            for e in await db.scalars(
                select(Event)
                .where(Event.id.in_([event_id, tonight_id]))
                .options(selectinload(Event.tiers))
            )
        }
    event, tonight = loaded[event_id], loaded[tonight_id]

    # Sales spread over the last 12 days on the dashboard event.
    # The first two tiers: the third ("Patron") goes on sale later.
    plan = [(i % len(BUYERS), 1 + i % 3, i % 2) for i in range(14)]
    orders = [
        await asyncio.to_thread(buy, api, origin, BUYERS[b][1], event, q, t) for b, q, t in plan
    ]
    async with SessionLocal() as db:
        days_ago_each = [11, 10, 9, 9, 7, 6, 6, 5, 4, 3, 3, 2, 1, 0]
        for days_ago, order_id in zip(days_ago_each, orders, strict=True):
            await db.execute(
                update(Order)
                .where(Order.id == uuid.UUID(order_id), Order.status == OrderStatus.PAID)
                .values(paid_at=Order.paid_at - timedelta(days=days_ago))
            )
        await db.commit()

    # Asha's ticket for tonight: shown with its QR, then scanned "Valid".
    tonight_order = await asyncio.to_thread(buy, api, origin, BUYERS[0][1], tonight, 2, 0)
    async with SessionLocal() as db:
        ticket_id = await db.scalar(
            select(Ticket.id)
            .where(Ticket.order_id == uuid.UUID(tonight_order))
            .order_by(Ticket.code)
            .limit(1)
        )
    await engine.dispose()
    print(
        json.dumps(
            {
                "password": PASSWORD,
                "organiser": seed.DEMO_EMAIL,
                "buyer": BUYERS[0][1],
                "event_id": str(event.id),
                "event_slug": event.slug,
                "tonight_id": str(tonight.id),
                "tonight_slug": tonight.slug,
                "ticket_id": str(ticket_id),
                "order_id": tonight_order,
            }
        )
    )


async def move_tonight(event_id: uuid.UUID) -> None:
    """Phase two (`screens_data.py tonight <event id>`), run after the Discover shot: move
    "tonight's" show to an evening slot with check-in open. Until then it is days away and on
    sale, so every card on Discover shows a price. Safe to run more than once."""
    settings = get_settings()
    if settings.app_env != "test" or not settings.demo_mode:
        sys.exit("screens_data.py runs only on the e2e stack (APP_ENV=test, DEMO_MODE=true).")
    async with SessionLocal() as db:
        event = await db.get(Event, event_id)
        assert event is not None
        start = evening_start(now_utc(), event.timezone)
        event.starts_at, event.ends_at = start, start + TONIGHT_LENGTH
        await db.commit()
    await engine.dispose()


if __name__ == "__main__":
    if sys.argv[1:2] == ["tonight"]:
        asyncio.run(move_tonight(uuid.UUID(sys.argv[2])))
    else:
        asyncio.run(main())
