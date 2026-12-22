"""Event emails (Milestone 11): "event changed" when a published event's date, time or place
changes, and a reminder in the 24 hours before the start.

Both are queued in the outbox inside the business transaction, one per buyer with a valid
ticket, with a ref_id that makes a repeat impossible (D-050).
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.modules.booking.models import Order
from app.modules.events import service as events_service
from app.modules.events.models import Event, EventStatus, TicketTier
from app.modules.events.schemas import EventUpdate
from app.modules.events.timeutil import to_local
from app.modules.notify import render
from app.modules.notify.models import Notification, NotificationKind
from app.modules.tickets import reminders
from app.modules.tickets.models import Ticket, TicketStatus
from tests.conftest import ClientFactory
from tests.test_booking import body, hold, make_event, make_users
from tests.test_tickets import pay, user_id_of

CHANGED = NotificationKind.EVENT_CHANGED
REMINDER = NotificationKind.EVENT_REMINDER


# --- Helpers ------------------------------------------------------------------------------


async def buy(event: Event, tier: TicketTier, user_id: uuid.UUID, quantity: int = 1) -> Order:
    """A paid order (tickets issued by the real payment path)."""
    order = await hold(user_id, body(event, [(tier, quantity)]))
    rzp_order = f"order_{uuid.uuid4().hex}"
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(razorpay_order_id=rzp_order)
        )
        await db.commit()
    await pay(order, rzp_order)
    return order


async def emails(kind: NotificationKind) -> list[Notification]:
    async with SessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Notification)
                    .where(Notification.kind == kind)
                    .order_by(Notification.created_at)
                )
            ).all()
        )


async def change(event: Event, **fields: object) -> None:
    """The organiser saves the event through the service (as the API does)."""
    async with SessionLocal() as db:
        actor = events_service.Actor(id=event.organiser_id, is_admin=False)
        loaded = await events_service.get_event(db, event.id, actor, write=True)
        await events_service.update_event(db, loaded, EventUpdate.model_validate(fields))


def local(moment: datetime, tz: str = "Asia/Kolkata") -> str:
    return to_local(moment, tz).isoformat()


async def age_tickets(event: Event, hours: float) -> None:
    """Pretend the tickets were bought `hours` ago."""
    async with SessionLocal() as db:
        await db.execute(
            update(Ticket)
            .where(Ticket.event_id == event.id)
            .values(issued_at=datetime.now(UTC) - timedelta(hours=hours))
        )
        await db.commit()


async def run_reminders(now: datetime | None = None) -> int:
    async with SessionLocal() as db:
        return await reminders.queue_reminders(db, now=now or datetime.now(UTC))


# --- "Event changed" ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("venue_name", "Peacock Feather Theatre"),
        ("venue_address", "3 Inkpot Marg"),
        ("city", "Pune"),
        ("timezone", "Asia/Dubai"),
    ],
)
async def test_a_place_or_zone_change_emails_each_holder_once(field: str, value: str) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    a, b = await make_users(2)
    await buy(event, tier, a, 2)
    await buy(event, tier, a, 1)  # a second order: still one email for this buyer
    await buy(event, tier, b, 1)

    await change(event, **{field: value})

    sent = await emails(CHANGED)
    assert sorted(n.user_id for n in sent) == sorted([a, b])  # type: ignore[type-var]


async def test_a_new_start_time_shows_old_and_new_in_the_event_zone() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    new_start = event.starts_at + timedelta(days=1)

    await change(
        event,
        starts_at_local=local(new_start),
        ends_at_local=local(new_start + timedelta(hours=2)),
    )

    (note,) = await emails(CHANGED)
    payload = note.payload or {}
    starts = next(c for c in payload["changes"] if c["field"] == "starts")
    assert starts["old"].endswith("IST") and starts["new"].endswith("IST")
    assert starts["old"] != starts["new"]
    assert payload["event"]["venue_name"] == "The Chuckle Cellar"
    assert payload["tickets_url"].endswith("/tickets")
    message = render.build(
        CHANGED, payload, render.Contact("x@example.com", "Asha"), idempotency_key="k"
    )
    assert starts["old"] in message.text and starts["new"] in message.text
    assert "refund" not in message.text.lower() and "refund" not in message.html.lower()
    assert "/tickets" in message.html


@pytest.mark.parametrize(
    "fields",
    [
        {"title": "A new title"},
        {"description": "New words"},
        {"category": "concert"},
        {"capacity": 5000},
    ],
)
async def test_other_changes_send_nothing(fields: dict[str, object]) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)

    await change(event, **fields)

    assert await emails(CHANGED) == []


async def test_saving_the_same_values_sends_nothing() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)

    await change(
        event,
        venue_name=event.venue_name,
        city=event.city,
        timezone="Asia/Kolkata",
        starts_at_local=local(event.starts_at),
        ends_at_local=local(event.ends_at),
    )

    assert await emails(CHANGED) == []


async def test_a_draft_change_sends_nothing() -> None:
    event, _ = await make_event(tiers=[{"quantity": 10}], status=EventStatus.DRAFT)
    await change(event, venue_name="Somewhere else")
    assert await emails(CHANGED) == []


async def test_buyers_with_only_void_tickets_are_not_emailed() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    keeper, refunded = await make_users(2)
    await buy(event, tier, keeper)
    gone = await buy(event, tier, refunded)
    async with SessionLocal() as db:
        await db.execute(
            update(Ticket).where(Ticket.order_id == gone.id).values(status=TicketStatus.VOID)
        )
        await db.commit()

    await change(event, venue_name="Peacock Feather Theatre")

    assert [n.user_id for n in await emails(CHANGED)] == [keeper]


async def test_two_separate_changes_send_two_emails() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)

    await change(event, venue_name="Peacock Feather Theatre")
    await change(event, venue_name="Monsoon Reel Cafe")

    sent = await emails(CHANGED)
    assert len(sent) == 2
    assert sent[0].ref_id != sent[1].ref_id
    assert [c["new"] for c in (sent[1].payload or {})["changes"]] == ["Monsoon Reel Cafe"]


async def test_a_change_that_rolls_back_queues_no_email() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)

    async with SessionLocal() as db:
        actor = events_service.Actor(id=event.organiser_id, is_admin=False)
        loaded = await events_service.get_event(db, event.id, actor, write=True)
        await events_service.apply_update(
            db, loaded, EventUpdate(venue_name="Peacock Feather Theatre")
        )
        await db.rollback()

    assert await emails(CHANGED) == []


async def test_the_api_previews_the_count_then_emails_after_the_commit(
    make_client: ClientFactory, deliveries: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == event.id)
            .values(organiser_id=await user_id_of(organiser))
        )
        await db.commit()
    buyers = await make_users(3)
    for buyer in buyers:
        await buy(event, tier, buyer)
    deliveries.clear()  # the ticket confirmations

    url = f"/api/organiser/events/{event.id}"
    preview = await organiser.post(f"{url}/change-preview", json={"city": "Pune"})
    assert preview.status_code == 200, preview.text
    assert preview.json()["recipients"] == 3
    assert [c["field"] for c in preview.json()["changes"]] == ["city"]
    assert await emails(CHANGED) == []  # a preview changes nothing
    quiet = await organiser.post(f"{url}/change-preview", json={"title": "Renamed"})
    assert quiet.json() == {"changes": [], "recipients": 3}

    saved = await organiser.patch(url, json={"city": "Pune"})
    assert saved.status_code == 200
    assert saved.json()["city"] == "Pune"
    sent = await emails(CHANGED)
    assert len(sent) == 3
    assert sorted(deliveries) == sorted(n.id for n in sent)


# --- Reminders ----------------------------------------------------------------------------


async def soon_event(hours: float = 5) -> tuple[Event, TicketTier]:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}], starts_in=timedelta(hours=hours))
    return event, tier


async def test_one_reminder_per_buyer_with_their_ticket_count() -> None:
    event, tier = await soon_event()
    a, b = await make_users(2)
    await buy(event, tier, a, 2)
    await buy(event, tier, a, 1)
    await buy(event, tier, b, 1)
    await age_tickets(event, hours=72)

    assert await run_reminders() == 2

    sent = {n.user_id: n.payload or {} for n in await emails(REMINDER)}
    assert sent[a]["ticket_count"] == 3
    assert sent[b]["ticket_count"] == 1
    message = render.build(
        REMINDER, sent[a], render.Contact("x@example.com", "Asha"), idempotency_key="k"
    )
    assert "3 tickets" in message.text and "The Chuckle Cellar" in message.text
    assert "/tickets" in message.html


async def test_running_the_cron_twice_or_at_once_sends_one_reminder() -> None:
    event, tier = await soon_event()
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    await age_tickets(event, hours=48)

    await asyncio.gather(run_reminders(), run_reminders())
    await run_reminders()

    assert len(await emails(REMINDER)) == 1


async def test_a_fresh_purchase_gets_no_reminder() -> None:
    event, tier = await soon_event()
    old, fresh = await make_users(2)
    await buy(event, tier, old)
    await age_tickets(event, hours=30)
    await buy(event, tier, fresh)  # bought just now, 5 hours before the start

    await run_reminders()

    assert [n.user_id for n in await emails(REMINDER)] == [old]


async def test_void_tickets_get_no_reminder() -> None:
    event, tier = await soon_event()
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    await age_tickets(event, hours=48)
    async with SessionLocal() as db:
        await db.execute(
            update(Ticket).where(Ticket.event_id == event.id).values(status=TicketStatus.VOID)
        )
        await db.commit()

    assert await run_reminders() == 0


@pytest.mark.parametrize("status", [EventStatus.CANCELLED, EventStatus.DRAFT])
async def test_no_reminder_for_cancelled_or_draft_events(status: EventStatus) -> None:
    event, tier = await soon_event()
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    await age_tickets(event, hours=48)
    async with SessionLocal() as db:
        await db.execute(update(Event).where(Event.id == event.id).values(status=status))
        await db.commit()

    assert await run_reminders() == 0


async def test_no_reminder_once_started_or_more_than_a_day_away() -> None:
    event, tier = await soon_event(hours=5)
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    await age_tickets(event, hours=72)

    assert await run_reminders(now=event.starts_at + timedelta(minutes=1)) == 0
    assert await run_reminders(now=event.starts_at - timedelta(hours=25)) == 0
    assert await run_reminders(now=event.starts_at - timedelta(hours=23)) == 1


async def test_a_reschedule_sends_a_new_reminder() -> None:
    event, tier = await soon_event(hours=5)
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    await age_tickets(event, hours=72)
    assert await run_reminders() == 1

    new_start = event.starts_at + timedelta(hours=3)
    await change(
        event,
        starts_at_local=local(new_start),
        ends_at_local=local(new_start + timedelta(hours=2)),
    )
    assert await run_reminders() == 1
    assert await run_reminders() == 0

    assert len(await emails(REMINDER)) == 2
    assert len(await emails(CHANGED)) == 1


async def test_a_reminder_run_that_rolls_back_queues_nothing() -> None:
    event, tier = await soon_event()
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    await age_tickets(event, hours=48)

    async with SessionLocal() as db:
        assert await reminders.queue_reminders(db, now=datetime.now(UTC), commit=False) == 1
        await db.rollback()

    assert await emails(REMINDER) == []


# --- D-076: nothing for an event that had already ended ------------------------------------


async def test_an_event_that_already_ended_sends_and_previews_nothing(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await buy(event, tier, buyer)
    # Whole minutes, like every event saved through the API.
    ended = datetime.now(UTC).replace(second=0, microsecond=0) - timedelta(hours=1)
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == event.id)
            .values(
                organiser_id=await user_id_of(organiser),
                starts_at=ended - timedelta(hours=2),
                ends_at=ended,
            )
        )
        await db.commit()

    url = f"/api/organiser/events/{event.id}"
    preview = await organiser.post(
        f"{url}/change-preview", json={"venue_name": "Peacock Feather Theatre"}
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["changes"] == []

    saved = await organiser.patch(url, json={"venue_name": "Peacock Feather Theatre"})
    assert saved.status_code == 200
    assert saved.json()["venue_name"] == "Peacock Feather Theatre"  # the edit itself still saves
    assert await emails(CHANGED) == []
