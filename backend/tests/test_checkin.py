"""Check-in (Milestone 8, D-054, D-055): per-event staff invites, the scan endpoint with its
one conditional UPDATE, undo, the scan window, the rate limit and the door stats.

Tickets come from real paid orders (`paid_order`, through `apply_payment`); the event is then
handed to a logged-in organiser and moved close to now so its scan window is open.
"""

import asyncio
import uuid
from datetime import timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

from httpx import AsyncClient, Response
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.modules.events.models import Event, EventStaff, EventStatus, StaffInvite
from app.modules.events.timeutil import now_utc
from app.modules.identity.models import User
from app.modules.notify import service as notify_service
from app.modules.notify.models import Notification, NotificationKind, NotificationStatus
from app.modules.tickets import codes, signing
from app.modules.tickets import service as tickets_service
from app.modules.tickets.models import Ticket, TicketStatus, VoidReason
from tests.conftest import ClientFactory
from tests.test_tickets import paid_order, user_id_of

# --- Helpers ------------------------------------------------------------------------------


async def door(
    organiser: AsyncClient,
    quantity: int = 3,
    *,
    starts_in: timedelta = timedelta(hours=1),
    length: timedelta = timedelta(hours=3),
    buyer_name: str = "Asha Rao",
) -> tuple[uuid.UUID, list[Ticket]]:
    """A paid order's event, now owned by `organiser` and starting `starts_in` from now."""
    order, issued = await paid_order(quantity)
    start = now_utc() + starts_in
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == order.event_id)
            .values(
                organiser_id=await user_id_of(organiser), starts_at=start, ends_at=start + length
            )
        )
        await db.execute(update(User).where(User.id == order.user_id).values(name=buyer_name))
        await db.commit()
    return order.event_id, issued


def qr(ticket: Ticket) -> dict[str, str]:
    return {"token": signing.sign_token(ticket.id, ticket.event_id)}


async def scan(client: AsyncClient, event_id: uuid.UUID, body: dict[str, str]) -> Response:
    return await client.post(f"/api/checkin/{event_id}/scan", json=body)


async def scan_ok(client: AsyncClient, event_id: uuid.UUID, body: dict[str, str]) -> dict[str, Any]:
    resp = await scan(client, event_id, body)
    assert resp.status_code == 200, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def ticket(ticket_id: uuid.UUID) -> Ticket:
    async with SessionLocal() as db:
        row = await db.get(Ticket, ticket_id)
        assert row is not None
        return row


async def email_of(client: AsyncClient) -> str:
    return str((await client.get("/api/auth/me")).json()["email"])


async def invite(organiser: AsyncClient, event_id: uuid.UUID, email: str) -> Response:
    return await organiser.post(
        f"/api/organiser/events/{event_id}/staff/invites", json={"email": email}
    )


async def invite_tokens(email: str) -> list[str]:
    """The tokens from the queued invite emails to `email`, oldest first."""
    async with SessionLocal() as db:
        rows = (
            await db.scalars(
                select(Notification)
                .where(
                    Notification.kind == NotificationKind.STAFF_INVITE,
                    Notification.to_email == email,
                )
                .order_by(Notification.created_at)
            )
        ).all()
    return [parse_qs(urlparse(r.payload["link"]).query)["token"][0] for r in rows if r.payload]


async def make_staff(
    make_client: ClientFactory, organiser: AsyncClient, event_id: uuid.UUID
) -> AsyncClient:
    staff = await make_client("buyer")
    email = await email_of(staff)
    assert (await invite(organiser, event_id, email)).status_code == 201
    (token,) = await invite_tokens(email)
    resp = await staff.post("/api/staff/accept", json={"token": token})
    assert resp.status_code == 200, resp.text
    return staff


# --- Scanning: the results ----------------------------------------------------------------


async def test_a_valid_ticket_checks_in_once_with_who_and_when(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    before = now_utc()

    data = await scan_ok(organiser, event_id, qr(first))

    assert data["result"] == "valid"
    assert data["first_name"] == "Asha"  # only the first name, nothing else personal
    assert data["ticket"] == {
        "id": str(first.id),
        "code": codes.display(first.code),
        "tier_name": "Tier 0",
    }
    assert "Rao" not in str(data) and "@" not in str(data)
    row = await ticket(first.id)
    assert row.status == TicketStatus.USED
    assert row.checked_in_by == await user_id_of(organiser)
    assert row.checked_in_at is not None and row.checked_in_at >= before

    again = await scan_ok(organiser, event_id, qr(first))
    assert again["result"] == "already_used"
    assert again["checked_in_by"] == "Organiser"  # the scanner's display name only
    assert again["checked_in_at"] is not None
    assert again["first_name"] is None


async def test_the_short_code_works_typed_loosely(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    typed = f"{first.code[:4].lower()}-{first.code[4:].lower()}".replace("0", "o")
    data = await scan_ok(organiser, event_id, {"code": typed})
    assert data["result"] == "valid"
    assert data["ticket"]["id"] == str(first.id)


async def test_ten_devices_scanning_one_ticket_at_once_admit_it_once(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    staff = await make_staff(make_client, organiser, event_id)
    devices = [organiser, staff] * 5

    for _ in range(3):  # a few rounds, so a lucky interleaving can't hide a race
        results = await asyncio.gather(*(scan_ok(d, event_id, qr(first)) for d in devices))
        outcomes = sorted(r["result"] for r in results)
        if outcomes.count("valid") == 1:
            assert outcomes == ["already_used"] * 9 + ["valid"]
        else:
            assert outcomes == ["already_used"] * 10  # later rounds: it's already in
        async with SessionLocal() as db:
            await db.execute(
                update(Ticket)
                .where(Ticket.id == first.id)
                .values(status=TicketStatus.VALID, checked_in_at=None, checked_in_by=None)
            )
            await db.commit()


async def test_void_tickets_say_why(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, issued = await door(organiser, 2)
    async with SessionLocal() as db:
        await tickets_service.void_order_tickets(db, issued[0].order_id, reason=VoidReason.REFUNDED)
        await db.commit()
    data = await scan_ok(organiser, event_id, qr(issued[0]))
    assert data["result"] == "void"
    assert data["void_reason"] == "refunded"
    assert data["first_name"] is None
    assert (await ticket(issued[0].id)).status == TicketStatus.VOID


async def test_a_ticket_for_another_event_is_wrong_event(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    _, (other, *_) = await door(organiser)  # same organiser, a different event

    by_qr = await scan_ok(organiser, event_id, qr(other))
    by_code = await scan_ok(organiser, event_id, {"code": other.code})

    assert by_qr["result"] == by_code["result"] == "wrong_event"
    assert by_qr["ticket"] is None and by_qr["first_name"] is None
    assert (await ticket(other.id)).status == TicketStatus.VALID


async def test_forged_garbage_and_unknown_tickets_are_invalid(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    token = qr(first)["token"]
    tampered = token[:-6] + ("AAAAAA" if not token.endswith("AAAAAA") else "BBBBBB")
    unknown = signing.sign_token(uuid.uuid4(), event_id)  # genuine signature, no such ticket

    for body in (
        {"token": tampered},
        {"token": "https://example.com/not-a-ticket"},
        {"token": unknown},
        {"code": "ZZZZ-ZZZZ"},
        {"code": "nope"},
    ):
        data = await scan_ok(organiser, event_id, body)
        assert data["result"] == "invalid", body
        assert data["ticket"] is None
    assert (await ticket(first.id)).status == TicketStatus.VALID


async def test_a_scan_needs_exactly_one_of_token_or_code(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    assert (await scan(organiser, event_id, {})).status_code == 422
    both = {**qr(first), "code": first.code}
    assert (await scan(organiser, event_id, both)).status_code == 422


# --- Scanning: when ----------------------------------------------------------------------


async def test_scanning_opens_12_hours_before_and_closes_6_hours_after(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    early_event, (early, *_) = await door(organiser, 1, starts_in=timedelta(hours=13))
    open_event, (opened, *_) = await door(organiser, 1, starts_in=timedelta(hours=11))
    late_event, (late, *_) = await door(
        organiser, 1, starts_in=-timedelta(hours=10), length=timedelta(hours=3)
    )
    still_event, (still, *_) = await door(
        organiser, 1, starts_in=-timedelta(hours=8), length=timedelta(hours=3)
    )

    too_early = await scan(organiser, early_event, qr(early))
    assert too_early.status_code == 409
    assert "Check-in opens" in too_early.json()["detail"]
    too_late = await scan(organiser, late_event, qr(late))
    assert too_late.status_code == 409
    assert "Check-in closed" in too_late.json()["detail"]
    assert (await scan_ok(organiser, open_event, qr(opened)))["result"] == "valid"
    assert (await scan_ok(organiser, still_event, qr(still)))["result"] == "valid"
    assert (await ticket(early.id)).status == TicketStatus.VALID
    assert (await ticket(late.id)).status == TicketStatus.VALID


async def test_a_cancelled_event_cant_be_scanned(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    async with SessionLocal() as db:
        await db.execute(
            update(Event).where(Event.id == event_id).values(status=EventStatus.CANCELLED)
        )
        await db.commit()
    resp = await scan(organiser, event_id, qr(first))
    assert resp.status_code == 409
    assert "cancelled" in resp.json()["detail"]


async def test_scans_are_rate_limited_per_user(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    other = await make_client("organiser")
    other_event, (theirs, *_) = await door(other)
    for i in range(20):
        assert (await scan(organiser, event_id, {"code": f"ZZZZ{i:04d}"})).status_code == 200
    blocked = await scan(organiser, event_id, {"code": "ZZZZ9999"})
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    # Someone else's scanning isn't affected.
    assert (await scan_ok(other, other_event, qr(theirs)))["result"] == "valid"


# --- Who may scan ------------------------------------------------------------------------


async def test_only_the_organiser_admins_and_the_events_staff_can_scan(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, issued = await door(organiser, 4)
    staff = await make_staff(make_client, organiser, event_id)
    admin = await make_client("admin")
    other_organiser = await make_client("organiser")
    buyer = await make_client("buyer")
    anon = await make_client("anon")

    assert (await scan_ok(organiser, event_id, qr(issued[0])))["result"] == "valid"
    assert (await scan_ok(staff, event_id, qr(issued[1])))["result"] == "valid"
    assert (await scan_ok(admin, event_id, qr(issued[2])))["result"] == "valid"
    for outsider in (other_organiser, buyer):
        resp = await scan(outsider, event_id, qr(issued[3]))
        assert resp.status_code == 404
        assert (await outsider.get(f"/api/checkin/{event_id}/stats")).status_code == 404
    assert (await scan(anon, event_id, qr(issued[3]))).status_code == 401
    assert (await ticket(issued[3].id)).status == TicketStatus.VALID


async def test_staff_see_the_scanner_and_nothing_else_of_the_organiser_area(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    staff = await make_staff(make_client, organiser, event_id)

    assert (await staff.get(f"/api/organiser/events/{event_id}")).status_code == 403
    assert (await staff.get(f"/api/organiser/events/{event_id}/staff")).status_code == 403
    me = await staff.get(f"/api/checkin/{event_id}")
    assert me.status_code == 200
    assert me.json()["role"] == "staff" and me.json()["can_undo"] is False
    assert (await organiser.get(f"/api/checkin/{event_id}")).json()["can_undo"] is True


async def test_the_scan_list_shows_my_events_today_and_upcoming(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    today, _ = await door(organiser)
    upcoming, _ = await door(organiser, 1, starts_in=timedelta(days=5))
    finished, _ = await door(organiser, 1, starts_in=-timedelta(days=2))
    staffed_elsewhere = await make_client("organiser")
    theirs, _ = await door(staffed_elsewhere)
    staff = await make_staff(make_client, staffed_elsewhere, theirs)
    stranger = await make_client("buyer")

    mine = (await organiser.get("/api/checkin/events")).json()
    assert [e["id"] for e in mine] == [str(today), str(upcoming)]  # soonest first
    assert mine[0]["is_open"] is True and mine[1]["is_open"] is False
    assert str(finished) not in str(mine)
    assert [e["id"] for e in (await staff.get("/api/checkin/events")).json()] == [str(theirs)]
    assert (await stranger.get("/api/checkin/events")).json() == []


# --- Undo --------------------------------------------------------------------------------


async def test_the_organiser_can_undo_a_check_in_and_staff_cant(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    staff = await make_staff(make_client, organiser, event_id)
    assert (await scan_ok(staff, event_id, qr(first)))["result"] == "valid"
    undo = f"/api/checkin/{event_id}/tickets/{first.id}/undo"

    denied = await staff.post(undo)
    assert denied.status_code == 403
    assert (await ticket(first.id)).status == TicketStatus.USED

    resp = await organiser.post(undo)
    assert resp.status_code == 200, resp.text
    row = await ticket(first.id)
    assert (row.status, row.checked_in_at, row.checked_in_by) == (TicketStatus.VALID, None, None)
    assert (await organiser.post(undo)).status_code == 409  # nothing to undo now

    stats = (await organiser.get(f"/api/checkin/{event_id}/stats")).json()
    assert [(s["result"], s["by"]) for s in stats["recent"][:2]] == [
        ("undone", "Organiser"),
        ("valid", "Buyer"),
    ]
    assert (await scan_ok(staff, event_id, qr(first)))["result"] == "valid"


async def test_admins_can_undo_and_other_organisers_cant_see_the_ticket(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    await scan_ok(organiser, event_id, qr(first))
    undo = f"/api/checkin/{event_id}/tickets/{first.id}/undo"
    assert (await (await make_client("organiser")).post(undo)).status_code == 404
    assert (await (await make_client("admin")).post(undo)).status_code == 200


# --- Stats -------------------------------------------------------------------------------


async def test_stats_count_checked_in_against_valid_tickets_per_tier(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, issued = await door(organiser, 4)
    async with SessionLocal() as db:  # one ticket moves to a second tier, one is void
        await db.execute(update(Ticket).where(Ticket.id == issued[3].id).values(tier_name="VIP"))
        await db.execute(
            update(Ticket)
            .where(Ticket.id == issued[2].id)
            .values(status=TicketStatus.VOID, void_reason=VoidReason.REFUNDED, tier_name="Balcony")
        )
        await db.commit()
    await scan_ok(organiser, event_id, qr(issued[0]))
    await scan_ok(organiser, event_id, qr(issued[3]))
    await scan_ok(organiser, event_id, qr(issued[0]))  # already used
    await scan_ok(organiser, event_id, {"code": "ZZZZ-ZZZZ"})  # invalid

    stats = (await organiser.get(f"/api/checkin/{event_id}/stats")).json()

    # Void tickets don't count, and a tier with only void tickets isn't listed.
    assert (stats["checked_in"], stats["total"]) == (2, 3)
    assert stats["tiers"] == [
        {"name": "Tier 0", "checked_in": 1, "total": 2},
        {"name": "VIP", "checked_in": 1, "total": 1},
    ]
    recent = stats["recent"]
    assert [r["result"] for r in recent] == ["invalid", "already_used", "valid", "valid"]
    assert recent[1]["code"] == codes.display(issued[0].code)
    assert recent[0]["code"] is None and recent[0]["tier_name"] is None
    assert all(r["by"] == "Organiser" for r in recent)


async def test_stats_show_only_the_last_10_scans(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser, 1)
    for i in range(12):
        await scan_ok(organiser, event_id, {"code": f"ZZZZ{i:04d}"})
    stats = (await organiser.get(f"/api/checkin/{event_id}/stats")).json()
    assert len(stats["recent"]) == 10


# --- Staff invites -----------------------------------------------------------------------


async def test_inviting_queues_one_email_with_a_7_day_link(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    resp = await invite(organiser, event_id, "  Door.Person@Example.com ")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["email"] == "door.person@example.com"

    async with SessionLocal() as db:
        (row,) = (await db.scalars(select(StaffInvite))).all()
        (note,) = (
            await db.scalars(
                select(Notification).where(Notification.kind == NotificationKind.STAFF_INVITE)
            )
        ).all()
    assert row.expires_at - row.created_at == timedelta(days=7)
    assert note.kind == NotificationKind.STAFF_INVITE
    assert (note.to_email, note.user_id, note.ref_id) == ("door.person@example.com", None, row.id)
    assert note.payload is not None
    token = parse_qs(urlparse(note.payload["link"]).query)["token"][0]
    assert "/staff/accept?token=" in note.payload["link"]
    assert row.token_hash != token and token not in str(row.__dict__)  # only the hash is kept
    assert note.payload["organiser_name"] == "Live Co"

    # The worker sends it to the invited address (no account needed), then forgets the link.
    async with SessionLocal() as db:
        assert await notify_service.deliver(db, note.id, now=now_utc())
    async with SessionLocal() as db:
        sent = await db.get(Notification, note.id)
        assert sent is not None and sent.status == NotificationStatus.SENT
        assert sent.payload is None  # the one-time link is gone


async def test_inviting_again_replaces_the_pending_invite(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    assert (await invite(organiser, event_id, "door@example.com")).status_code == 201
    assert (await invite(organiser, event_id, "door@example.com")).status_code == 201
    listed = (await organiser.get(f"/api/organiser/events/{event_id}/staff")).json()
    assert [i["email"] for i in listed["invites"]] == ["door@example.com"]
    old, new = await invite_tokens("door@example.com")
    staff = await make_client("buyer")
    async with SessionLocal() as db:
        await db.execute(
            update(User).where(User.id == await user_id_of(staff)).values(email="door@example.com")
        )
        await db.commit()
    assert (await staff.post("/api/staff/accept", json={"token": old})).status_code == 400
    assert (await staff.post("/api/staff/accept", json={"token": new})).status_code == 200


async def test_accepting_needs_the_invited_email_and_works_once(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    invited = await make_client("buyer")
    someone_else = await make_client("buyer")
    email = await email_of(invited)
    await invite(organiser, event_id, email)
    (token,) = await invite_tokens(email)

    wrong = await someone_else.post("/api/staff/accept", json={"token": token})
    assert wrong.status_code == 403
    assert "different email" in wrong.json()["detail"]
    anon = await make_client("anon")
    assert (await anon.post("/api/staff/accept", json={"token": token})).status_code == 401

    ok = await invited.post("/api/staff/accept", json={"token": token})
    assert ok.status_code == 200
    assert ok.json()["event_id"] == str(event_id)
    assert ok.json()["event_title"] == "Stand-up Night"
    reused = await invited.post("/api/staff/accept", json={"token": token})
    assert reused.status_code == 400

    listed = (await organiser.get(f"/api/organiser/events/{event_id}/staff")).json()
    assert [s["email"] for s in listed["staff"]] == [email]
    assert listed["invites"] == []


async def test_an_expired_or_unknown_invite_fails(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    invited = await make_client("buyer")
    email = await email_of(invited)
    await invite(organiser, event_id, email)
    (token,) = await invite_tokens(email)
    async with SessionLocal() as db:
        await db.execute(update(StaffInvite).values(expires_at=now_utc() - timedelta(seconds=1)))
        await db.commit()

    for t in (token, "not-a-real-token-at-all-123456"):
        resp = await invited.post("/api/staff/accept", json={"token": t})
        assert resp.status_code == 400
        assert "expired or was already used" in resp.json()["detail"]
    async with SessionLocal() as db:
        assert (await db.scalars(select(EventStaff))).all() == []
    listed = (await organiser.get(f"/api/organiser/events/{event_id}/staff")).json()
    assert listed["invites"][0]["expired"] is True


async def test_removing_staff_stops_their_scanning(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, (first, *_) = await door(organiser)
    staff = await make_staff(make_client, organiser, event_id)
    staff_id = await user_id_of(staff)

    resp = await organiser.delete(f"/api/organiser/events/{event_id}/staff/{staff_id}")
    assert resp.status_code == 204
    assert (await scan(staff, event_id, qr(first))).status_code == 404
    assert (await staff.get("/api/checkin/events")).json() == []
    assert (await ticket(first.id)).status == TicketStatus.VALID


async def test_organisers_can_cancel_pending_invites(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    created = (await invite(organiser, event_id, "door@example.com")).json()
    resp = await organiser.delete(f"/api/organiser/events/{event_id}/staff/invites/{created['id']}")
    assert resp.status_code == 204
    (token,) = await invite_tokens("door@example.com")
    staff = await make_client("buyer")
    async with SessionLocal() as db:
        await db.execute(
            update(User).where(User.id == await user_id_of(staff)).values(email="door@example.com")
        )
        await db.commit()
    assert (await staff.post("/api/staff/accept", json={"token": token})).status_code == 400


async def test_only_the_events_own_organiser_manages_its_staff(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    other = await make_client("organiser")
    admin = await make_client("admin")
    buyer = await make_client("buyer")

    assert (await invite(other, event_id, "x@example.com")).status_code == 404
    assert (await other.get(f"/api/organiser/events/{event_id}/staff")).status_code == 404
    assert (await invite(buyer, event_id, "x@example.com")).status_code == 403
    # Admins can look but, as with the rest of the event, only the organiser changes it.
    assert (await admin.get(f"/api/organiser/events/{event_id}/staff")).status_code == 200
    assert (await invite(admin, event_id, "x@example.com")).status_code == 403


async def test_invites_refuse_existing_staff_the_organiser_and_cancelled_events(
    make_client: ClientFactory,
) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    staff = await make_staff(make_client, organiser, event_id)

    again = await invite(organiser, event_id, await email_of(staff))
    assert again.status_code == 409
    assert "already" in again.json()["detail"]
    own = await invite(organiser, event_id, await email_of(organiser))
    assert own.status_code == 409
    assert (await invite(organiser, event_id, "not an email")).status_code == 422

    async with SessionLocal() as db:
        await db.execute(
            update(Event).where(Event.id == event_id).values(status=EventStatus.CANCELLED)
        )
        await db.commit()
    assert (await invite(organiser, event_id, "late@example.com")).status_code == 409


async def test_invites_are_rate_limited_per_organiser(make_client: ClientFactory) -> None:
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    for i in range(20):
        assert (await invite(organiser, event_id, f"p{i}@example.com")).status_code == 201
    assert (await invite(organiser, event_id, "p99@example.com")).status_code == 429


async def test_an_invite_accepted_in_another_tab_meanwhile_cant_be_used_again(
    make_client: ClientFactory,
) -> None:
    """Tab B reads the invite while tab A is accepting it; B must then fail, not add a second
    acceptance (the conditional UPDATE re-checks accepted_at after waiting for A)."""
    organiser = await make_client("organiser")
    event_id, _ = await door(organiser)
    invited = await make_client("buyer")
    email = await email_of(invited)
    await invite(organiser, event_id, email)
    (token,) = await invite_tokens(email)

    async with SessionLocal() as tab_a:
        await tab_a.execute(update(StaffInvite).values(accepted_at=now_utc()))  # row locked
        tab_b = asyncio.create_task(invited.post("/api/staff/accept", json={"token": token}))
        await asyncio.sleep(0.5)  # B has read "not accepted yet" and waits for the row lock
        assert not tab_b.done()
        await tab_a.commit()
    resp = await tab_b
    assert resp.status_code == 400
    async with SessionLocal() as db:
        assert (await db.scalars(select(EventStaff))).all() == []
