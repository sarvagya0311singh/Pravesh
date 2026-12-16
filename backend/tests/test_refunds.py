"""Organiser refunds and refunds on cancel (Milestone 9, D-061, D-062).

Orders are paid through the real `apply_payment`; Razorpay's Refunds API is faked with
respx, and refund webhooks are signed exactly like Razorpay signs them. Refund jobs are
captured by the `refunds` fixture and run by hand, as the worker would.
"""

import asyncio
import uuid
from datetime import timedelta
from typing import Any

import httpx
import pytest
import respx
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.db import SessionLocal
from app.modules.booking.models import Order, OrderStatus
from app.modules.events.models import Event, PromoCode, TicketTier
from app.modules.events.timeutil import now_utc
from app.modules.notify.models import Notification, NotificationKind
from app.modules.payments import jobs
from app.modules.payments import service as payments
from app.modules.payments.models import Payment, PaymentStatus
from app.modules.payments.razorpay import RazorpayPayment
from app.modules.tickets.models import TicketStatus
from tests.conftest import ClientFactory
from tests.test_booking import NOW, body, hold, make_event, make_promo, make_users, tier_counts
from tests.test_checkin import make_staff, qr, scan_ok
from tests.test_payments import order_status, payment_entity, signed
from tests.test_tickets import tickets_of, user_id_of

# --- Helpers ------------------------------------------------------------------------------


async def organiser_event(
    organiser: AsyncClient,
    *,
    tiers: list[dict[str, Any]] | None = None,
    starts_in: timedelta = timedelta(hours=1),
) -> tuple[Event, list[TicketTier]]:
    """A published event owned by the logged-in `organiser`, starting `starts_in` from now."""
    event, made = await make_event(tiers=tiers or [{"quantity": 10}], starts_in=starts_in)
    start = now_utc() + starts_in
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == event.id)
            .values(
                organiser_id=await user_id_of(organiser),
                starts_at=start,
                ends_at=start + timedelta(hours=3),
            )
        )
        await db.commit()
    return event, made


async def paid(
    event: Event,
    items: list[tuple[TicketTier, int]],
    *,
    promo: str | None = None,
    user_id: uuid.UUID | None = None,
) -> tuple[Order, Payment]:
    """A buyer's hold on `event`, paid through apply_payment (as the webhook would)."""
    if user_id is None:
        (user_id,) = await make_users(1)
    order = await hold(user_id, body(event, items, promo))
    rzp_order = f"order_{uuid.uuid4().hex[:14]}"
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(razorpay_order_id=rzp_order)
        )
        await db.commit()
    entity = payment_entity(order, rzp_order)
    async with SessionLocal() as db:
        await payments.apply_payment(db, RazorpayPayment.from_entity(entity), now=NOW)
        await db.commit()
    assert await order_status(order.id) == OrderStatus.PAID
    return order, await payment_of(order.id)


async def payment_of(order_id: uuid.UUID) -> Payment:
    async with SessionLocal() as db:
        row = await db.scalar(select(Payment).where(Payment.order_id == order_id))
    assert row is not None
    return row


def refund_url(event_id: uuid.UUID, order_id: uuid.UUID) -> str:
    return f"/api/organiser/events/{event_id}/orders/{order_id}/refund"


async def refund(
    client: AsyncClient, event_id: uuid.UUID, order_id: uuid.UUID, reason: str = "Duplicate"
) -> httpx.Response:
    return await client.post(refund_url(event_id, order_id), json={"reason": reason})


async def refund_notices(payment_id: uuid.UUID) -> list[Notification]:
    async with SessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Notification).where(
                        Notification.kind == NotificationKind.REFUND_NOTICE,
                        Notification.ref_id == payment_id,
                    )
                )
            ).all()
        )


async def promo_used(promo: PromoCode) -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(PromoCode.used_count).where(PromoCode.id == promo.id)) or 0


def mock_refund(
    rzp: respx.MockRouter, payment: Payment, refund_id: str = "rfnd_one", status: str = "pending"
) -> respx.Route:
    return rzp.post(f"/payments/{payment.razorpay_payment_id}/refund").respond(
        json={
            "id": refund_id,
            "entity": "refund",
            "amount": payment.amount_paise,
            "currency": "INR",
            "payment_id": payment.razorpay_payment_id,
            "status": status,
        }
    )


def refund_event(event: str, payment: Payment, refund_id: str) -> dict[str, Any]:
    """A Razorpay refund webhook body (refund.processed / refund.failed): both the refund and
    the payment entities, as Razorpay's docs show."""
    status = event.split(".", 1)[1]
    return {
        "entity": "event",
        "account_id": "acc_test",
        "event": event,
        "contains": ["refund", "payment"],
        "payload": {
            "refund": {
                "entity": {
                    "id": refund_id,
                    "entity": "refund",
                    "amount": payment.amount_paise,
                    "currency": "INR",
                    "payment_id": payment.razorpay_payment_id,
                    "notes": {},
                    "receipt": None,
                    "status": status,
                    "speed_processed": "normal",
                    "speed_requested": "normal",
                }
            },
            "payment": {
                "entity": {
                    "id": payment.razorpay_payment_id,
                    "entity": "payment",
                    "amount": payment.amount_paise,
                    "currency": "INR",
                    "status": "refunded" if status == "processed" else "captured",
                    "captured": True,
                }
            },
        },
        "created_at": 1765000000,
    }


async def send_refund_webhook(
    server: AsyncClient,
    event: str,
    payment: Payment,
    refund_id: str,
    *,
    event_id: str | None = None,
) -> httpx.Response:
    raw, signature = signed(refund_event(event, payment, refund_id))
    return await server.post(
        "/api/payments/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature,
            "x-razorpay-event-id": event_id or f"evt_{uuid.uuid4().hex[:14]}",
        },
    )


async def refunded_by_job(
    rzp: respx.MockRouter, refunds: list[uuid.UUID], payment: Payment, refund_id: str
) -> respx.Route:
    """Run the queued refund job against a fake Razorpay that accepts the refund."""
    route = mock_refund(rzp, payment, refund_id)
    assert refunds == [payment.id]
    assert await jobs.refund_payment({}, refunds.pop()) is True
    return route


# --- Refunding one order (D-061) ----------------------------------------------------------


async def test_refund_voids_tickets_returns_seats_and_queues_one_job(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 2)])
    assert await tier_counts(tier) == (2, 2)

    resp = await refund(organiser, event.id, order.id, "  Customer asked twice  ")
    assert resp.status_code == 200, resp.text
    assert resp.json() == {
        "order_id": str(order.id),
        "status": "refund_pending",
        "tickets_voided": 2,
        "seats_returned": True,
        "promo_returned": False,
    }

    assert await order_status(order.id) == OrderStatus.REFUND_PENDING
    assert await tier_counts(tier) == (0, 0)  # the event hasn't started: seats are for sale
    assert {(t.status, t.void_reason) for t in await tickets_of(order.id)} == {
        (TicketStatus.VOID, "organiser_refund")
    }
    assert refunds == [payment.id]
    async with SessionLocal() as db:
        row = await db.get(Order, order.id)
        assert row is not None
        assert row.refund_reason == "Customer asked twice"
        assert row.refund_requested_by == await user_id_of(organiser)
    (notice,) = await refund_notices(payment.id)
    assert notice.user_id == order.user_id
    assert notice.payload is not None
    assert notice.payload["reason"] == "organiser_refund"
    assert notice.payload["note"] == "Customer asked twice"
    assert notice.payload["amount_paise"] == order.total_paise


async def test_a_refunded_ticket_scans_as_void(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, _ = await paid(event, [(tier, 1)])
    (ticket,) = await tickets_of(order.id)
    assert (await refund(organiser, event.id, order.id)).status_code == 200

    data = await scan_ok(organiser, event.id, qr(ticket))
    assert data["result"] == "void"
    assert data["void_reason"] == "organiser_refund"


async def test_refund_after_the_event_started_keeps_the_seats_sold(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, _ = await paid(event, [(tier, 2)])
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == event.id)
            .values(starts_at=now_utc() - timedelta(hours=1))
        )
        await db.commit()

    resp = await refund(organiser, event.id, order.id)
    assert resp.status_code == 200
    assert resp.json()["seats_returned"] is False
    assert await tier_counts(tier) == (2, 2)
    assert {t.status for t in await tickets_of(order.id)} == {TicketStatus.VOID}


async def test_a_double_click_refunds_once(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 2)])

    results = await asyncio.gather(*(refund(organiser, event.id, order.id) for _ in range(5)))

    assert sorted(r.status_code for r in results) == [200, 409, 409, 409, 409]
    assert refunds == [payment.id]
    assert len(await refund_notices(payment.id)) == 1
    assert await tier_counts(tier) == (0, 0)  # seats given back once, not five times


async def test_refunding_returns_the_promo_use_only_if_it_was_counted(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    promo = await make_promo(event, max_uses=5)
    counted, _ = await paid(event, [(tier, 1)], promo="SAVE10")
    uncounted, _ = await paid(event, [(tier, 1)], promo="SAVE10")
    assert await promo_used(promo) == 2
    # D-046's edge: a late payment honoured while the code was fully used isn't counted.
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == uncounted.id).values(promo_use_counted=False)
        )
        await db.execute(update(PromoCode).where(PromoCode.id == promo.id).values(used_count=1))
        await db.commit()

    first = await refund(organiser, event.id, uncounted.id)
    assert first.json()["promo_returned"] is False
    assert await promo_used(promo) == 1

    second = await refund(organiser, event.id, counted.id)
    assert second.json()["promo_returned"] is True
    assert await promo_used(promo) == 0


async def test_holds_and_payments_keep_the_promo_flag_in_step(refunds: list[uuid.UUID]) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    await make_promo(event, max_uses=5)
    order, _ = await paid(event, [(tier, 1)], promo="SAVE10")
    async with SessionLocal() as db:
        row = await db.get(Order, order.id)
        assert row is not None and row.promo_use_counted is True
    plain, _ = await paid(event, [(tier, 1)])
    async with SessionLocal() as db:
        row = await db.get(Order, plain.id)
        assert row is not None and row.promo_use_counted is False


async def test_refund_needs_a_reason_of_at_most_200_characters(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, _ = await paid(event, [(tier, 1)])
    url = refund_url(event.id, order.id)

    assert (await organiser.post(url, json={})).status_code == 422
    assert (await organiser.post(url, json={"reason": "   "})).status_code == 422
    assert (await organiser.post(url, json={"reason": "x" * 201})).status_code == 422
    assert await order_status(order.id) == OrderStatus.PAID
    assert (await organiser.post(url, json={"reason": "x" * 200})).status_code == 200


async def test_only_paid_orders_can_be_refunded(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    (buyer,) = await make_users(1)
    pending = await hold(buyer, body(event, [(tier, 1)]))

    resp = await refund(organiser, event.id, pending.id)
    assert resp.status_code == 409
    assert "paid" in resp.json()["detail"]

    order, _ = await paid(event, [(tier, 1)])
    assert (await refund(organiser, event.id, order.id)).status_code == 200
    again = await refund(organiser, event.id, order.id)
    assert again.status_code == 409
    assert "already" in again.json()["detail"]
    assert refunds  # one job, from the one refund that happened


async def test_an_order_of_another_event_is_not_found(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    mine, _ = await organiser_event(organiser)
    other_event, (other_tier,) = await make_event(tiers=[{"quantity": 5}])
    order, _ = await paid(other_event, [(other_tier, 1)])

    assert (await refund(organiser, mine.id, order.id)).status_code == 404
    assert await order_status(order.id) == OrderStatus.PAID


async def test_who_may_refund(make_client: ClientFactory, refunds: list[uuid.UUID]) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    staff = await make_staff(make_client, organiser, event.id)
    other_organiser = await make_client("organiser")
    buyer = await make_client("buyer")
    anon = await make_client("anon")
    admin = await make_client("admin")
    order, _ = await paid(event, [(tier, 1)])

    assert (await refund(staff, event.id, order.id)).status_code == 403
    assert (await refund(buyer, event.id, order.id)).status_code == 403
    assert (await refund(other_organiser, event.id, order.id)).status_code == 404
    assert (await refund(anon, event.id, order.id)).status_code == 401
    assert await order_status(order.id) == OrderStatus.PAID
    assert refunds == []

    assert (await refund(admin, event.id, order.id)).status_code == 200


# --- The refund job and Razorpay's refund webhooks ---------------------------------------


async def test_the_refund_job_sends_the_idempotency_header_and_marks_refunded(
    make_client: ClientFactory, rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 2)])
    await refund(organiser, event.id, order.id, "Wrong date")

    route = await refunded_by_job(rzp, refunds, payment, "rfnd_job")

    request = route.calls.last.request
    assert request.headers["X-Refund-Idempotency"] == f"pravesh-refund-{payment.id}"
    assert b"organiser_refund" in request.content  # the reason travels in the notes
    assert await order_status(order.id) == OrderStatus.REFUNDED
    row = await payment_of(order.id)
    assert row.status == PaymentStatus.REFUNDED
    assert row.refund_id == "rfnd_job"
    assert row.refund_status == "pending"
    assert {(t.status, t.void_reason) for t in await tickets_of(order.id)} == {
        (TicketStatus.VOID, "organiser_refund")
    }

    # Running the job again changes nothing and calls Razorpay no more.
    assert await jobs.refund_payment({}, payment.id) is False
    assert route.call_count == 1


async def test_refund_processed_is_recorded_once(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 1)])
    await refund(organiser, event.id, order.id)
    await refunded_by_job(rzp, refunds, payment, "rfnd_ok")

    resp = await send_refund_webhook(server, "refund.processed", payment, "rfnd_ok", event_id="e1")
    assert resp.status_code == 200
    first = await payment_of(order.id)
    assert first.refund_status == "processed"
    assert first.refund_processed_at is not None

    # The same event again (a redelivery), and a twin with a new event id: nothing changes.
    await send_refund_webhook(server, "refund.processed", payment, "rfnd_ok", event_id="e1")
    await send_refund_webhook(server, "refund.processed", payment, "rfnd_ok")
    again = await payment_of(order.id)
    assert again.refund_processed_at == first.refund_processed_at
    assert again.status == PaymentStatus.REFUNDED
    assert await order_status(order.id) == OrderStatus.REFUNDED


async def test_refund_processed_before_the_job_finished_still_settles_the_order(
    make_client: ClientFactory, server: AsyncClient, refunds: list[uuid.UUID]
) -> None:
    """Webhooks can overtake our own bookkeeping: the refund is done either way."""
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 1)])
    await refund(organiser, event.id, order.id)

    resp = await send_refund_webhook(server, "refund.processed", payment, "rfnd_fast")
    assert resp.status_code == 200
    row = await payment_of(order.id)
    assert (row.status, row.refund_id, row.refund_status) == (
        PaymentStatus.REFUNDED,
        "rfnd_fast",
        "processed",
    )
    assert await order_status(order.id) == OrderStatus.REFUNDED


async def test_a_failed_refund_warns_and_never_revalidates_the_tickets(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 2)])
    await refund(organiser, event.id, order.id)
    await refunded_by_job(rzp, refunds, payment, "rfnd_bad")

    resp = await send_refund_webhook(server, "refund.failed", payment, "rfnd_bad", event_id="f1")
    assert resp.status_code == 200
    row = await payment_of(order.id)
    assert row.status == PaymentStatus.REFUND_FAILED
    assert row.refund_status == "failed"
    assert row.refund_failed_at is not None
    assert row.refunded_at is None
    assert await order_status(order.id) == OrderStatus.REFUND_PENDING  # money not back yet
    assert {t.status for t in await tickets_of(order.id)} == {TicketStatus.VOID}
    failed_at = row.refund_failed_at

    # Duplicates are ignored; the reconcile cron never retries a failed refund by itself.
    await send_refund_webhook(server, "refund.failed", payment, "rfnd_bad", event_id="f1")
    await send_refund_webhook(server, "refund.failed", payment, "rfnd_bad")
    assert (await payment_of(order.id)).refund_failed_at == failed_at
    rzp.get(url__regex=r"/orders/.*/payments").respond(json={"count": 0, "items": []})
    async with SessionLocal() as db:
        await payments.reconcile(db, now=now_utc() + timedelta(minutes=30))
    assert refunds == []
    assert await jobs.refund_payment({}, payment.id) is False


async def test_a_late_captured_webhook_does_not_reopen_a_failed_refund(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 1)])
    await refund(organiser, event.id, order.id)
    await refunded_by_job(rzp, refunds, payment, "rfnd_x")
    await send_refund_webhook(server, "refund.failed", payment, "rfnd_x")

    async with SessionLocal() as db:
        rzp_order = await db.scalar(select(Order.razorpay_order_id).where(Order.id == order.id))
        assert rzp_order is not None
        entity = payment_entity(order, rzp_order, id=payment.razorpay_payment_id)
        applied = await payments.apply_payment(db, RazorpayPayment.from_entity(entity), now=NOW)
        await db.commit()
    assert applied.outcome == payments.Outcome.ALREADY
    assert (await payment_of(order.id)).status == PaymentStatus.REFUND_FAILED
    assert refunds == []


async def test_retry_after_a_failed_refund_uses_a_new_idempotency_key(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 1)])
    await refund(organiser, event.id, order.id)
    await refunded_by_job(rzp, refunds, payment, "rfnd_first")
    await send_refund_webhook(server, "refund.failed", payment, "rfnd_first")

    staff = await make_staff(make_client, organiser, event.id)
    assert (await staff.post(refund_url(event.id, order.id) + "/retry")).status_code == 403

    resp = await organiser.post(refund_url(event.id, order.id) + "/retry")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "refund_pending"
    assert refunds == [payment.id]
    # Razorpay won't re-run a request whose refund already failed under the same key.
    rzp.routes.clear()
    route = await refunded_by_job(rzp, refunds, payment, "rfnd_second")
    assert route.calls.last.request.headers["X-Refund-Idempotency"] == (
        f"pravesh-refund-{payment.id}-r1"
    )
    row = await payment_of(order.id)
    assert (row.status, row.refund_id) == (PaymentStatus.REFUNDED, "rfnd_second")
    assert await order_status(order.id) == OrderStatus.REFUNDED

    # Nothing failed now, so there's nothing to retry.
    assert (await organiser.post(refund_url(event.id, order.id) + "/retry")).status_code == 409


async def test_a_refund_failed_event_for_an_older_refund_is_ignored(
    make_client: ClientFactory,
    server: AsyncClient,
    rzp: respx.MockRouter,
    refunds: list[uuid.UUID],
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser)
    order, payment = await paid(event, [(tier, 1)])
    await refund(organiser, event.id, order.id)
    await refunded_by_job(rzp, refunds, payment, "rfnd_current")

    await send_refund_webhook(server, "refund.failed", payment, "rfnd_someone_else")
    assert (await payment_of(order.id)).status == PaymentStatus.REFUNDED


# --- Cancelling an event refunds everyone (D-062) ----------------------------------------


async def test_cancelling_an_event_refunds_every_paid_order_once(
    make_client: ClientFactory, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser, starts_in=timedelta(days=3))
    first, first_payment = await paid(event, [(tier, 2)])
    second, second_payment = await paid(event, [(tier, 1)])
    (holder,) = await make_users(1)
    pending = await hold(holder, body(event, [(tier, 1)]))

    resp = await organiser.post(f"/api/organiser/events/{event.id}/cancel")
    assert resp.status_code == 200, resp.text

    assert await order_status(first.id) == OrderStatus.REFUND_PENDING
    assert await order_status(second.id) == OrderStatus.REFUND_PENDING
    assert await order_status(pending.id) == OrderStatus.CANCELLED
    assert sorted(refunds) == sorted([first_payment.id, second_payment.id])
    for payment in (first_payment, second_payment):
        (notice,) = await refund_notices(payment.id)
        assert notice.payload is not None
        assert notice.payload["reason"] == "event_cancelled_refund"
        row = await db_payment(payment.id)
        assert row.refund_requested_at is not None
        assert row.refund_reason == "event_cancelled"
    for order in (first, second):
        assert {(t.status, t.void_reason) for t in await tickets_of(order.id)} == {
            (TicketStatus.VOID, "event_cancelled")
        }

    # Cancelling again is refused and changes nothing more.
    assert (await organiser.post(f"/api/organiser/events/{event.id}/cancel")).status_code == 409
    assert len(refunds) == 2
    for payment in (first_payment, second_payment):
        assert len(await refund_notices(payment.id)) == 1


async def test_the_cancel_refund_hook_is_idempotent(refunds: list[uuid.UUID]) -> None:
    from app.modules.payments import refunds as organiser_refunds

    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    order, payment = await paid(event, [(tier, 2)])
    async with SessionLocal() as db:
        assert await organiser_refunds.refund_event_orders(db, event.id) == 1
        await db.commit()
    async with SessionLocal() as db:
        assert await organiser_refunds.refund_event_orders(db, event.id) == 0
        await db.commit()
    assert len(await refund_notices(payment.id)) == 1
    assert await order_status(order.id) == OrderStatus.REFUND_PENDING


async def test_a_cancel_refund_goes_through_the_job_to_refunded(
    make_client: ClientFactory, rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    organiser = await make_client("organiser")
    event, (tier,) = await organiser_event(organiser, starts_in=timedelta(days=3))
    order, payment = await paid(event, [(tier, 1)])
    await organiser.post(f"/api/organiser/events/{event.id}/cancel")

    route = await refunded_by_job(rzp, refunds, payment, "rfnd_cancel")
    assert b"event_cancelled" in route.calls.last.request.content
    assert await order_status(order.id) == OrderStatus.REFUNDED


async def db_payment(payment_id: uuid.UUID) -> Payment:
    async with SessionLocal() as db:
        row = await db.get(Payment, payment_id)
    assert row is not None
    return row


@pytest.mark.parametrize("reason", ["organiser_refund", "event_cancelled_refund"])
def test_refund_notice_wording(reason: str) -> None:
    from app.modules.notify import render

    message = render.build(
        NotificationKind.REFUND_NOTICE,
        {
            "event_title": "Stand-up Night",
            "amount_paise": 99800,
            "order_ref": "ABCD1234",
            "reason": reason,
            **({"note": "Show <moved>"} if reason == "organiser_refund" else {}),
        },
        render.Contact(email="a@example.com", name="Asha"),
        idempotency_key="k",
    )
    assert "₹998" in message.text
    if reason == "organiser_refund":
        assert "organiser refunded" in message.text
        assert "Show <moved>" in message.text
        assert "Show &lt;moved&gt;" in message.html  # the organiser's words are escaped
    else:
        assert "cancelled this event" in message.text
        assert "reason" not in message.text
    assert "no longer valid" in message.text
