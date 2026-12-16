"""Organiser dashboard, overview, attendees and CSV exports (Milestone 9, D-059, D-060).

Every number is checked against a scenario built from real holds and payments: paid,
refunded, expired and still-held orders.
"""

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.modules.booking import service as booking
from app.modules.booking.models import Order
from app.modules.dashboard import exports
from app.modules.dashboard.models import ExportLog
from app.modules.events.models import Event, EventStatus
from app.modules.events.timeutil import now_utc
from app.modules.identity.models import User
from app.modules.payments import order_ref
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.tickets.models import Ticket
from tests.conftest import ClientFactory
from tests.test_booking import body, hold, make_users
from tests.test_checkin import make_staff, qr, scan_ok
from tests.test_refunds import organiser_event, paid, refund, refunded_by_job
from tests.test_tickets import tickets_of, user_id_of


async def dashboard(client: AsyncClient, event_id: uuid.UUID) -> dict[str, Any]:
    resp = await client.get(f"/api/organiser/events/{event_id}/dashboard")
    assert resp.status_code == 200, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def name_buyer(order: Order, name: str, email: str | None = None) -> None:
    values: dict[str, Any] = {"name": name}
    if email:
        values["email"] = email
    async with SessionLocal() as db:
        await db.execute(update(User).where(User.id == order.user_id).values(**values))
        await db.commit()


async def set_paid_at(order: Order, moment: datetime) -> None:
    async with SessionLocal() as db:
        await db.execute(update(Order).where(Order.id == order.id).values(paid_at=moment))
        await db.commit()


# --- The event dashboard ------------------------------------------------------------------


async def test_dashboard_numbers_match_a_mixed_scenario(
    make_client: ClientFactory, rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (front, balcony) = await organiser_event(
        organiser,
        tiers=[{"quantity": 10, "price_paise": 49900}, {"quantity": 5, "price_paise": 99900}],
    )
    paid_front, _ = await paid(event, [(front, 2)])  # ₹998
    paid_balcony, _ = await paid(event, [(balcony, 1)])  # ₹999
    refunded, refunded_payment = await paid(event, [(front, 1)])  # ₹499, then refunded
    await refund(organiser, event.id, refunded.id, "Asked to cancel")
    await refunded_by_job(rzp, refunds, refunded_payment, "rfnd_dash")
    (late, holder) = await make_users(2)
    expired = await hold(late, body(event, [(balcony, 1)]))
    async with SessionLocal() as db:  # the hold ran out
        await booking.release_expired(db, now=expired.hold_expires_at + timedelta(seconds=1))
    await hold(holder, body(event, [(front, 1)]))  # still held
    await name_buyer(paid_front, "Asha Rao")

    data = await dashboard(organiser, event.id)

    assert data["event"]["id"] == str(event.id)
    assert data["event"]["refund_returns_seats"] is True
    assert [
        (t["name"], t["quantity"], t["sold"], t["held"], t["remaining"]) for t in data["tiers"]
    ] == [("Tier 0", 10, 2, 1, 7), ("Tier 1", 5, 1, 0, 4)]
    assert data["totals"] == {"quantity": 15, "sold": 3, "held": 1, "remaining": 11}
    assert data["money"] == {
        "gross_paise": 99800 + 99900 + 49900,
        "refunded_paise": 49900,
        "refunding_paise": 0,
        "net_paise": 99800 + 99900,
    }
    assert {s["status"]: (s["orders"], s["tickets"]) for s in data["orders_by_status"]} == {
        "paid": (2, 3),
        "refunded": (1, 1),
        "expired": (1, 1),
        "pending_payment": (1, 1),
    }
    assert sum(day["tickets"] for day in data["sales_by_day"]) == 3  # paid orders only
    recent = data["recent_orders"]
    assert [r["id"] for r in recent] == [str(refunded.id), str(paid_balcony.id), str(paid_front.id)]
    assert recent[0]["status"] == "refunded"
    assert recent[0]["refund_reason"] == "Asked to cancel"
    assert recent[2]["buyer_name"] == "Asha Rao"
    assert recent[2]["total_paise"] == 99800
    assert recent[2]["tickets"] == 2
    assert "email" not in recent[2]
    assert data["refunds"] == {"pending": 0, "refunded": 1, "failed": []}


async def test_money_counts_refunds_in_progress(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(
        organiser, tiers=[{"quantity": 10, "price_paise": 50000}]
    )
    first, _ = await paid(event, [(tier, 1)])
    order, _ = await paid(event, [(tier, 2)])
    await refund(organiser, event.id, order.id)
    async with SessionLocal() as db:  # a wrong-amount payment held for review isn't revenue
        db.add(
            Payment(
                order_id=first.id,
                razorpay_payment_id="pay_review",
                razorpay_order_id="order_review",
                amount_paise=100,
                currency="INR",
                status=PaymentStatus.CAPTURED,
                review_note="amount 100 paise instead of the order total 50000",
            )
        )
        await db.commit()

    data = await dashboard(organiser, event.id)
    assert data["money"] == {
        "gross_paise": 150000,
        "refunded_paise": 0,
        "refunding_paise": 100000,
        "net_paise": 50000,
    }
    assert data["refunds"]["pending"] == 1


async def test_failed_refunds_show_on_the_dashboard(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    from tests.test_refunds import send_refund_webhook

    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 1)])
    await name_buyer(order, "Ravi Kumar")
    await refund(organiser, event.id, order.id)
    await refunded_by_job(rzp, refunds, payment, "rfnd_f")
    await send_refund_webhook(server, "refund.failed", payment, "rfnd_f")

    data = await dashboard(organiser, event.id)
    (failed,) = data["refunds"]["failed"]
    assert failed["order_id"] == str(order.id)
    assert failed["buyer_name"] == "Ravi Kumar"
    assert failed["amount_paise"] == order.total_paise
    assert failed["failed_at"]
    assert data["recent_orders"][0]["refund_failed"] is True
    assert data["refunds"]["pending"] == 1


async def test_daily_sales_buckets_use_the_events_time_zone(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    late_evening, _ = await paid(event, [(tier, 2)])
    after_midnight, _ = await paid(event, [(tier, 1)])
    # 23:30 and 00:30 in India (UTC+5:30) are different days, though the same UTC day.
    await set_paid_at(late_evening, datetime(2026, 12, 10, 18, 0, tzinfo=UTC))
    await set_paid_at(after_midnight, datetime(2026, 12, 10, 19, 0, tzinfo=UTC))

    days = (await dashboard(organiser, event.id))["sales_by_day"]
    assert days[0] == {"date": "2026-12-10", "tickets": 2}
    assert days[1] == {"date": "2026-12-11", "tickets": 1}
    assert days[2] == {"date": "2026-12-12", "tickets": 0}  # quiet days are shown as 0

    async with SessionLocal() as db:
        await db.execute(update(Event).where(Event.id == event.id).values(timezone="UTC"))
        await db.commit()
    days = (await dashboard(organiser, event.id))["sales_by_day"]
    assert days[0] == {"date": "2026-12-10", "tickets": 3}


async def test_dashboard_shows_live_check_in(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, _ = await paid(event, [(tier, 3)])
    first, *_ = await tickets_of(order.id)
    await scan_ok(organiser, event.id, qr(first))

    checkin = (await dashboard(organiser, event.id))["checkin"]
    assert (checkin["checked_in"], checkin["total"]) == (1, 3)
    assert checkin["tiers"] == [{"name": "Tier 0", "checked_in": 1, "total": 3}]
    assert checkin["recent"][0]["result"] == "valid"


async def test_who_may_see_the_dashboard(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, _ = await organiser_event(organiser)
    staff = await make_staff(make_client, organiser, event.id)
    url = f"/api/organiser/events/{event.id}/dashboard"

    assert (await staff.get(url)).status_code == 403
    assert (await (await make_client("organiser")).get(url)).status_code == 404
    assert (await (await make_client("anon")).get(url)).status_code == 401
    assert (await (await make_client("admin")).get(url)).status_code == 200
    unknown = f"/api/organiser/events/{uuid.uuid4()}/dashboard"
    assert (await organiser.get(unknown)).status_code == 404


# --- Overview -----------------------------------------------------------------------------


async def test_overview_has_per_event_numbers_and_upcoming_totals(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    upcoming, (tier,) = await organiser_event(
        organiser, tiers=[{"quantity": 40, "price_paise": 50000}], starts_in=timedelta(days=5)
    )
    await paid(upcoming, [(tier, 2)])
    past, (past_tier,) = await organiser_event(
        organiser, tiers=[{"quantity": 10, "price_paise": 20000}], starts_in=timedelta(days=2)
    )
    await paid(past, [(past_tier, 1)])
    async with SessionLocal() as db:  # it has happened since
        start = now_utc() - timedelta(days=1)
        await db.execute(
            update(Event)
            .where(Event.id == past.id)
            .values(starts_at=start, ends_at=start + timedelta(hours=2))
        )
        await db.commit()
    someone_elses, (other_tier,) = await organiser_event(await make_client("organiser"))
    await paid(someone_elses, [(other_tier, 1)])

    resp = await organiser.get("/api/organiser/overview")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    rows = {row["id"]: row for row in data["events"]}
    assert set(rows) == {str(upcoming.id), str(past.id)}
    assert (rows[str(upcoming.id)]["sold"], rows[str(upcoming.id)]["capacity"]) == (2, 40)
    assert rows[str(upcoming.id)]["net_paise"] == 100000
    assert rows[str(upcoming.id)]["status"] == "published"
    assert rows[str(past.id)]["net_paise"] == 20000
    assert data["upcoming"] == {"events": 1, "sold": 2, "capacity": 40, "net_paise": 100000}


async def test_overview_capacity_is_the_tier_total(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, _ = await organiser_event(organiser, tiers=[{"quantity": 3}, {"quantity": 4}])
    async with SessionLocal() as db:
        await db.execute(update(Event).where(Event.id == event.id).values(status=EventStatus.DRAFT))
        await db.commit()
    data = (await organiser.get("/api/organiser/overview")).json()
    (row,) = data["events"]
    assert (row["sold"], row["capacity"], row["status"]) == (0, 7, "draft")
    assert data["upcoming"]["events"] == 0  # drafts aren't upcoming events yet


# --- Attendees ----------------------------------------------------------------------------


async def attendees(client: AsyncClient, event_id: uuid.UUID, **params: Any) -> dict[str, Any]:
    resp = await client.get(f"/api/organiser/events/{event_id}/attendees", params=params)
    assert resp.status_code == 200, resp.text
    data: dict[str, Any] = resp.json()
    return data


async def attendee_scenario(
    organiser: AsyncClient,
) -> tuple[Event, list[Any], Order, Order]:
    event, tiers = await organiser_event(organiser, tiers=[{"quantity": 10}, {"quantity": 10}])
    asha, _ = await paid(event, [(tiers[0], 2)])
    ravi, _ = await paid(event, [(tiers[1], 1)])
    await name_buyer(asha, "Asha Rao", "asha.rao@example.com")
    await name_buyer(ravi, "Ravi Kumar", "ravi@example.com")
    return event, tiers, asha, ravi


async def test_attendee_rows_have_ticket_buyer_and_order(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, _, _asha, ravi = await attendee_scenario(organiser)
    (ravi_ticket,) = await tickets_of(ravi.id)
    await scan_ok(organiser, event.id, qr(ravi_ticket))

    data = await attendees(organiser, event.id)
    assert data["total"] == 3
    row = next(r for r in data["items"] if r["order_id"] == str(ravi.id))
    assert row["code"] == f"{ravi_ticket.code[:4]}-{ravi_ticket.code[4:]}"
    assert row["tier_name"] == "Tier 1"
    assert row["status"] == "used"
    assert row["checked_in_at"]
    assert row["checked_in_by"] == "Organiser"
    assert row["buyer_name"] == "Ravi Kumar"
    assert row["buyer_email"] == "ravi@example.com"
    assert row["paid_at"]
    assert (row["order_status"], row["order_tickets"], row["order_total_paise"]) == (
        "paid",
        1,
        ravi.total_paise,
    )


async def test_attendees_search_by_name_email_or_code(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, _, asha, ravi = await attendee_scenario(organiser)
    (ravi_ticket,) = await tickets_of(ravi.id)

    def orders(data: dict[str, Any]) -> set[str]:
        return {r["order_id"] for r in data["items"]}

    assert orders(await attendees(organiser, event.id, q="asha")) == {str(asha.id)}
    assert orders(await attendees(organiser, event.id, q="RAVI@EXAMPLE")) == {str(ravi.id)}
    typed = f"{ravi_ticket.code[:4].lower()}-{ravi_ticket.code[4:].lower()}"
    assert orders(await attendees(organiser, event.id, q=typed)) == {str(ravi.id)}
    assert (await attendees(organiser, event.id, q="nobody"))["total"] == 0
    assert (await attendees(organiser, event.id, q="%"))["total"] == 0  # no wildcards


async def test_attendees_filter_by_tier_and_status_and_paginate(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, tiers, _asha, ravi = await attendee_scenario(organiser)
    await refund(organiser, event.id, ravi.id)

    by_tier = await attendees(organiser, event.id, tier=str(tiers[0].id))
    assert by_tier["total"] == 2
    assert {r["tier_name"] for r in by_tier["items"]} == {"Tier 0"}
    void = await attendees(organiser, event.id, status="void")
    assert [r["order_id"] for r in void["items"]] == [str(ravi.id)]
    assert void["items"][0]["void_reason"] == "organiser_refund"

    first = await attendees(organiser, event.id, page=1, per_page=2)
    second = await attendees(organiser, event.id, page=2, per_page=2)
    assert (first["total"], first["page"], first["per_page"]) == (3, 1, 2)
    assert len(first["items"]) == 2 and len(second["items"]) == 1
    assert not {r["id"] for r in first["items"]} & {r["id"] for r in second["items"]}

    bad = await organiser.get(
        f"/api/organiser/events/{event.id}/attendees", params={"status": "nonsense"}
    )
    assert bad.status_code == 422


async def test_only_the_organiser_and_admins_see_attendees(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, *_ = await attendee_scenario(organiser)
    staff = await make_staff(make_client, organiser, event.id)
    for path in ("attendees", "exports/attendees.csv", "exports/orders.csv"):
        url = f"/api/organiser/events/{event.id}/{path}"
        assert (await staff.get(url)).status_code == 403, path
        assert (await (await make_client("organiser")).get(url)).status_code == 404, path
        assert (await (await make_client("admin")).get(url)).status_code == 200, path


# --- CSV exports --------------------------------------------------------------------------


def parse_csv(content: bytes) -> list[list[str]]:
    assert content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM, so Excel reads ₹ and names right
    return list(csv.reader(io.StringIO(content[3:].decode("utf-8"))))


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ('=HYPERLINK("http://x")', '\'=HYPERLINK("http://x")'),
        ("+91 98200", "'+91 98200"),
        ("-2+3", "'-2+3"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\tTab", "'\tTab"),
        ("\rReturn", "'\rReturn"),
        ("Asha Rao", "Asha Rao"),
        ("", ""),
        ("a=b", "a=b"),
    ],
)
def test_csv_cells_that_look_like_formulas_are_defused(value: str, expected: str) -> None:
    assert exports.safe_cell(value) == expected


async def test_attendee_csv(make_client: ClientFactory, refunds: list[uuid.UUID]) -> None:
    organiser = await make_client("organiser")
    event, _, asha, ravi = await attendee_scenario(organiser)
    await name_buyer(ravi, '=HYPERLINK("http://evil")')
    await set_paid_at(asha, datetime(2026, 12, 10, 18, 0, tzinfo=UTC))  # 11:30 PM in India

    resp = await organiser.get(f"/api/organiser/events/{event.id}/exports/attendees.csv")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    today = now_utc().astimezone(__import__("zoneinfo").ZoneInfo(event.timezone)).date()
    assert resp.headers["content-disposition"] == (
        f'attachment; filename="{event.slug}-attendees-{today.isoformat()}.csv"'
    )
    rows = parse_csv(resp.content)
    assert rows[0] == [
        "Ticket code",
        "Tier",
        "Ticket status",
        "Checked in at",
        "Checked in by",
        "Buyer name",
        "Buyer email",
        "Order",
        "Order id",
        "Paid at",
    ]
    assert len(rows) == 4
    evil = next(r for r in rows[1:] if r[8] == str(ravi.id))
    assert evil[5] == '\'=HYPERLINK("http://evil")'
    assert evil[7] == order_ref(ravi.id)
    asha_rows = [r for r in rows[1:] if r[8] == str(asha.id)]
    assert {r[9] for r in asha_rows} == {"2026-12-10 23:30"}  # the event's time zone
    assert {r[6] for r in asha_rows} == {"asha.rao@example.com"}

    async with SessionLocal() as db:
        (log,) = (await db.scalars(select(ExportLog))).all()
    assert (log.event_id, log.user_id, log.kind) == (
        event.id,
        await user_id_of(organiser),
        "attendees",
    )


async def test_orders_csv_has_rupees_with_two_decimals(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, _, asha, ravi = await attendee_scenario(organiser)
    await refund(organiser, event.id, ravi.id, "-Duplicate booking")

    resp = await organiser.get(f"/api/organiser/events/{event.id}/exports/orders.csv")
    assert resp.status_code == 200
    assert f'filename="{event.slug}-orders-' in resp.headers["content-disposition"]
    rows = parse_csv(resp.content)
    assert rows[0] == [
        "Order",
        "Order id",
        "Status",
        "Buyer name",
        "Buyer email",
        "Tickets",
        "Tiers",
        "Subtotal (₹)",
        "Discount (₹)",
        "Total (₹)",
        "Promo code",
        "Paid at",
        "Refund reason",
    ]
    by_id = {r[1]: r for r in rows[1:]}
    assert set(by_id) == {str(asha.id), str(ravi.id)}
    assert by_id[str(asha.id)][0] == order_ref(asha.id)
    assert by_id[str(asha.id)][2:10] == [
        "paid",
        "Asha Rao",
        "asha.rao@example.com",
        "2",
        "Tier 0 × 2",  # noqa: RUF001
        "998.00",
        "0.00",
        "998.00",
    ]
    assert by_id[str(ravi.id)][2] == "refund_pending"
    assert by_id[str(ravi.id)][12] == "'-Duplicate booking"


async def test_exports_are_rate_limited(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, *_ = await attendee_scenario(organiser)
    url = f"/api/organiser/events/{event.id}/exports/attendees.csv"
    for _ in range(exports.EXPORTS_PER_HOUR):
        assert (await organiser.get(url)).status_code == 200
    limited = await organiser.get(url)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) > 0


async def test_large_exports_stream_in_batches(
    make_client: ClientFactory, refunds: list[uuid.UUID], monkeypatch: pytest.MonkeyPatch
) -> None:
    """250 tickets with a batch size of 100: the rows are fetched 100 at a time and written
    out as they come, never all loaded at once."""
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, _ = await paid(event, [(tier, 1)])
    (only,) = await tickets_of(order.id)
    async with SessionLocal() as db:
        db.add_all(
            Ticket(
                order_id=order.id,
                order_item_id=only.order_item_id,
                seat_number=n,
                event_id=event.id,
                tier_id=tier.id,
                tier_name=tier.name,
                user_id=order.user_id,
                code=f"{n:08d}",
            )
            for n in range(2, 251)
        )
        await db.commit()

    from app.modules.tickets import attendees as attendee_module

    monkeypatch.setattr(exports, "BATCH", 100)
    sizes: list[int] = []
    real = attendee_module.attendee_batch

    async def spy(*args: Any, **kwargs: Any) -> Any:
        batch = await real(*args, **kwargs)
        sizes.append(len(batch))
        return batch

    monkeypatch.setattr(attendee_module, "attendee_batch", spy)
    resp = await organiser.get(f"/api/organiser/events/{event.id}/exports/attendees.csv")
    assert resp.status_code == 200
    assert len(parse_csv(resp.content)) == 251
    assert sizes[:3] == [100, 100, 50]
    assert max(sizes) <= 100
