"""Ticket extras (Milestone 11): "Email my tickets again" and "Add to calendar"."""

import uuid
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.modules.events.models import Event
from app.modules.notify import render
from app.modules.notify.models import Notification, NotificationKind
from app.modules.tickets import calendar
from app.modules.tickets.models import Ticket, TicketStatus
from tests.conftest import ClientFactory
from tests.test_booking import make_event
from tests.test_event_emails import buy
from tests.test_tickets import user_id_of

RESEND = NotificationKind.TICKET_RESEND


async def bought(client: AsyncClient, quantity: int = 2) -> tuple[uuid.UUID, list[Ticket]]:
    """The client's user pays for `quantity` tickets; returns the order id and its tickets."""
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    order = await buy(event, tier, await user_id_of(client), quantity)
    async with SessionLocal() as db:
        tickets = list(
            (
                await db.scalars(
                    select(Ticket).where(Ticket.order_id == order.id).order_by(Ticket.code)
                )
            ).all()
        )
    return order.id, tickets


async def notes(kind: NotificationKind) -> list[Notification]:
    async with SessionLocal() as db:
        return list((await db.scalars(select(Notification).where(Notification.kind == kind))).all())


def resend_url(order_id: uuid.UUID) -> str:
    return f"/api/me/orders/{order_id}/email-tickets"


# --- Email my tickets again ---------------------------------------------------------------


async def test_resending_queues_a_new_email_with_only_the_valid_tickets(
    make_client: ClientFactory, deliveries: list[uuid.UUID]
) -> None:
    buyer = await make_client("buyer")
    order_id, (kept, used) = await bought(buyer, 2)
    async with SessionLocal() as db:
        await db.execute(
            update(Ticket).where(Ticket.id == used.id).values(status=TicketStatus.USED)
        )
        await db.commit()
    deliveries.clear()

    resp = await buyer.post(resend_url(order_id))
    assert resp.status_code == 202, resp.text

    (note,) = await notes(RESEND)
    payload = note.payload or {}
    assert [t["id"] for t in payload["tickets"]] == [str(kept.id)]
    assert deliveries == [note.id]
    message = render.build(
        RESEND, payload, render.Contact("x@example.com", "Asha"), idempotency_key="k"
    )
    assert len(message.images) == 1  # one QR per valid ticket
    assert "sent again" in message.subject.lower() or "again" in message.subject.lower()


async def test_the_original_confirmation_stays_one_email(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    order_id, _ = await bought(buyer, 1)
    for _ in range(2):
        assert (await buyer.post(resend_url(order_id))).status_code == 202

    confirmations = await notes(NotificationKind.TICKET_CONFIRMATION)
    assert [n.ref_id for n in confirmations] == [order_id]
    assert len(await notes(RESEND)) == 2


async def test_only_three_resends_per_order_an_hour(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    order_id, _ = await bought(buyer, 1)
    for _ in range(3):
        assert (await buyer.post(resend_url(order_id))).status_code == 202
    blocked = await buyer.post(resend_url(order_id))
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert len(await notes(RESEND)) == 3


async def test_only_the_buyer_can_resend(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    stranger = await make_client("buyer")
    order_id, _ = await bought(buyer, 1)

    assert (await stranger.post(resend_url(order_id))).status_code == 404
    assert (await stranger.post(resend_url(uuid.uuid4()))).status_code == 404
    assert (await (await make_client("anon")).post(resend_url(order_id))).status_code == 401
    assert await notes(RESEND) == []


async def test_an_order_with_no_valid_tickets_has_nothing_to_resend(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    order_id, _ = await bought(buyer, 2)
    async with SessionLocal() as db:
        await db.execute(
            update(Ticket).where(Ticket.order_id == order_id).values(status=TicketStatus.VOID)
        )
        await db.commit()

    resp = await buyer.post(resend_url(order_id))
    assert resp.status_code == 409
    assert await notes(RESEND) == []


# --- Add to calendar ----------------------------------------------------------------------


def test_text_is_escaped_for_ics() -> None:
    assert calendar.escape("a, b; c\\d\nnext\r\nline") == "a\\, b\\; c\\\\d\\nnext\\nline"


def test_long_lines_are_folded_at_75_octets_without_splitting_characters() -> None:
    line = "SUMMARY:" + "₹" * 60  # 3 bytes each
    folded = calendar.fold(line)
    parts = folded.split("\r\n")
    assert all(len(p.encode()) <= 75 for p in parts)
    assert all(p.startswith(" ") for p in parts[1:])
    assert "".join(p[1:] if i else p for i, p in enumerate(parts)) == line


def test_the_ics_has_utc_times_a_stable_uid_the_venue_and_the_link() -> None:
    event_id = uuid.uuid4()
    start = datetime(2026, 12, 26, 14, 30, tzinfo=UTC)
    args = {
        "event_id": event_id,
        "title": "Comedy, live; tonight",
        "starts_at": start,
        "ends_at": start + timedelta(hours=2),
        "venue_name": "The Chuckle Cellar",
        "venue_address": "Basement, 7 Pun Street",
        "city": "Mumbai",
        "ticket_url": "http://localhost:5180/tickets/abc",
        "code": "ABCD-1234",
        "tier_name": "General",
    }
    first = calendar.build_ics(**args, now=start - timedelta(days=3))  # type: ignore[arg-type]
    again = calendar.build_ics(**args, now=start - timedelta(days=1))  # type: ignore[arg-type]

    lines = first.split("\r\n")
    assert first.endswith("\r\n")
    assert "DTSTART:20261226T143000Z" in lines
    assert "DTEND:20261226T163000Z" in lines
    assert "SUMMARY:Comedy\\, live\\; tonight" in lines
    assert "LOCATION:The Chuckle Cellar\\, Basement\\, 7 Pun Street\\, Mumbai" in lines
    assert "URL:http://localhost:5180/tickets/abc" in lines
    uid = next(line for line in lines if line.startswith("UID:"))
    assert uid in again.split("\r\n")  # the same event keeps its UID
    assert lines[0] == "BEGIN:VCALENDAR" and lines[-2] == "END:VCALENDAR"


async def test_the_calendar_download_is_for_the_owner_of_a_valid_upcoming_ticket(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    _, (ticket,) = await bought(buyer, 1)
    url = f"/api/me/tickets/{ticket.id}/calendar.ics"

    resp = await buyer.get(url)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/calendar")
    assert "attachment" in resp.headers["content-disposition"]
    assert ".ics" in resp.headers["content-disposition"]
    assert "BEGIN:VEVENT" in resp.text
    assert f"/tickets/{ticket.id}" in resp.text

    assert (await (await make_client("buyer")).get(url)).status_code == 404

    async with SessionLocal() as db:
        await db.execute(
            update(Ticket).where(Ticket.id == ticket.id).values(status=TicketStatus.VOID)
        )
        await db.commit()
    assert (await buyer.get(url)).status_code == 409


async def test_no_calendar_file_after_the_event(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    _, (ticket,) = await bought(buyer, 1)
    past = datetime.now(UTC) - timedelta(days=1)
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == ticket.event_id)
            .values(starts_at=past - timedelta(hours=2), ends_at=past)
        )
        await db.commit()
    assert (await buyer.get(f"/api/me/tickets/{ticket.id}/calendar.ics")).status_code == 409
