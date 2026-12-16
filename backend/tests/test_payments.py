"""Payments (Milestone 6): Razorpay orders, webhook, verification, reconciliation, late
payments and refunds (D-041 to D-045).

Razorpay is never called for real: every HTTP call goes through `respx`, which answers for
https://api.razorpay.com/v1. Webhooks are signed here with the test webhook secret, exactly
as Razorpay signs them (HMAC-SHA256 of the raw body, hex).
"""

import asyncio
import hashlib
import hmac
import json
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
import pytest
import respx
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import func, select, update

from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.modules.booking import service as booking
from app.modules.booking.models import Order, OrderStatus
from app.modules.events.models import Event, EventStatus, TicketTier
from app.modules.payments import jobs
from app.modules.payments import service as payments
from app.modules.payments.models import Payment, WebhookEvent
from app.modules.payments.schemas import VerifyIn
from tests.conftest import ClientFactory
from tests.test_booking import NOW, body, hold, make_event, make_promo, make_users, tier_counts

API = "https://api.razorpay.com/v1"
WEBHOOK_SECRET = "whsec_test_only"
KEY_SECRET = "test_key_secret"


# --- Helpers ------------------------------------------------------------------------------


def soon(**delta: float) -> datetime:
    """The real clock moved forward (order rows carry the database's created_at)."""
    return datetime.now(UTC) + timedelta(**delta)


@pytest.fixture
def rzp() -> Iterator[respx.MockRouter]:
    """A fake Razorpay. Any call without a matching route fails the test."""
    with respx.mock(base_url=API, assert_all_called=False) as router:
        yield router


@pytest.fixture
def refunds() -> Iterator[list[uuid.UUID]]:
    """Captures refund jobs instead of sending them to Redis; tests run them by hand."""
    queued: list[uuid.UUID] = []

    async def fake_enqueue(payment_id: uuid.UUID) -> None:
        queued.append(payment_id)

    original = payments.enqueue_refund
    payments.enqueue_refund = fake_enqueue
    yield queued
    payments.enqueue_refund = original


@pytest.fixture
async def server() -> AsyncIterator[AsyncClient]:
    """A client like Razorpay's servers: no cookies and no Origin header."""
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


async def pending_order(
    quantity: int = 2, *, tier_quantity: int = 10, user_id: uuid.UUID | None = None
) -> tuple[Order, TicketTier, str]:
    """A hold that already has a Razorpay order id (as if /pay had been called)."""
    event, (tier,) = await make_event(tiers=[{"quantity": tier_quantity}])
    if user_id is None:
        (user_id,) = await make_users(1)
    order = await hold(user_id, body(event, [(tier, quantity)]))
    rzp_order = f"order_{uuid.uuid4().hex[:14]}"
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(razorpay_order_id=rzp_order)
        )
        await db.commit()
    return order, tier, rzp_order


def payment_entity(order: Order, rzp_order: str, **over: Any) -> dict[str, Any]:
    return {
        "id": f"pay_{uuid.uuid4().hex[:14]}",
        "entity": "payment",
        "amount": order.total_paise,
        "currency": "INR",
        "status": "captured",
        "captured": True,
        "order_id": rzp_order,
        "method": "upi",
        "error_code": None,
        "error_description": None,
        **over,
    }


def signed(payload: dict[str, Any], secret: str = WEBHOOK_SECRET) -> tuple[bytes, str]:
    raw = json.dumps(payload).encode()
    return raw, hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def webhook_payload(event: str, payment: dict[str, Any]) -> dict[str, Any]:
    payload: dict[str, Any] = {"payment": {"entity": payment}}
    if event == "order.paid":
        payload["order"] = {"entity": {"id": payment["order_id"], "status": "paid"}}
    return {
        "entity": "event",
        "event": event,
        "contains": list(payload),
        "payload": payload,
        "created_at": 1765000000,
    }


async def send_webhook(
    client: AsyncClient,
    event: str,
    payment: dict[str, Any],
    *,
    event_id: str | None = None,
) -> httpx.Response:
    raw, signature = signed(webhook_payload(event, payment))
    return await client.post(
        "/api/payments/webhook",
        content=raw,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": signature,
            "x-razorpay-event-id": event_id or f"evt_{uuid.uuid4().hex[:14]}",
        },
    )


async def order_status(order_id: uuid.UUID) -> OrderStatus:
    async with SessionLocal() as db:
        status = await db.scalar(select(Order.status).where(Order.id == order_id))
    assert status is not None
    return status


async def payments_of(order_id: uuid.UUID) -> list[Payment]:
    async with SessionLocal() as db:
        return list((await db.scalars(select(Payment).where(Payment.order_id == order_id))).all())


async def count(model: type[Any]) -> int:
    async with SessionLocal() as db:
        return await db.scalar(select(func.count()).select_from(model)) or 0


def checkout_signature(rzp_order: str, payment_id: str, secret: str = KEY_SECRET) -> str:
    message = f"{rzp_order}|{payment_id}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


async def expire(order: Order) -> None:
    """Let the hold run out and release it, like the 30-second cron would."""
    async with SessionLocal() as db:
        await booking.release_expired(db, now=order.hold_expires_at + timedelta(seconds=1))


# --- Webhook ------------------------------------------------------------------------------


async def test_signed_webhook_marks_the_order_paid(server: AsyncClient) -> None:
    order, tier, rzp_order = await pending_order(2)
    payment = payment_entity(order, rzp_order)

    resp = await send_webhook(server, "payment.captured", payment)

    assert resp.status_code == 200, resp.text
    assert await order_status(order.id) == OrderStatus.PAID
    assert await tier_counts(tier) == (2, 2)  # reserved already counted them; now sold too
    (row,) = await payments_of(order.id)
    assert (row.razorpay_payment_id, row.status, row.amount_paise) == (
        payment["id"],
        "captured",
        order.total_paise,
    )
    async with SessionLocal() as db:
        paid_at = await db.scalar(select(Order.paid_at).where(Order.id == order.id))
    assert paid_at is not None


@pytest.mark.parametrize("problem", ["missing", "wrong-secret", "body-changed", "not-hex"])
async def test_badly_signed_webhooks_are_rejected(server: AsyncClient, problem: str) -> None:
    order, tier, rzp_order = await pending_order(2)
    raw, signature = signed(webhook_payload("payment.captured", payment_entity(order, rzp_order)))
    headers = {"Content-Type": "application/json", "x-razorpay-event-id": "evt_bad"}
    if problem == "wrong-secret":
        headers["X-Razorpay-Signature"] = signed(json.loads(raw), "someone-else")[1]
    elif problem == "body-changed":
        headers["X-Razorpay-Signature"] = signature
        raw = raw.replace(b'"upi"', b'"card"')  # same JSON shape, one byte group changed
    elif problem == "not-hex":
        headers["X-Razorpay-Signature"] = "zz" * 32

    resp = await server.post("/api/payments/webhook", content=raw, headers=headers)

    assert resp.status_code == 400
    assert await order_status(order.id) == OrderStatus.PENDING_PAYMENT
    assert await tier_counts(tier) == (2, 0)
    assert await count(Payment) == 0
    assert await count(WebhookEvent) == 0


async def test_the_same_event_id_is_processed_once(server: AsyncClient) -> None:
    order, tier, rzp_order = await pending_order(2)
    first = payment_entity(order, rzp_order)
    assert (await send_webhook(server, "payment.captured", first, event_id="evt_1")).is_success

    # A redelivery with the same id does nothing, even if (oddly) its body differs.
    other = payment_entity(order, rzp_order, status="failed", captured=False)
    again = await send_webhook(server, "payment.failed", other, event_id="evt_1")

    assert again.status_code == 200
    assert await count(WebhookEvent) == 1
    assert [p.razorpay_payment_id for p in await payments_of(order.id)] == [first["id"]]
    assert await tier_counts(tier) == (2, 2)


async def test_payment_captured_and_order_paid_confirm_once(
    server: AsyncClient, refunds: list[uuid.UUID]
) -> None:
    order, tier, rzp_order = await pending_order(3)
    payment = payment_entity(order, rzp_order)

    a, b = await asyncio.gather(
        send_webhook(server, "payment.captured", payment),
        send_webhook(server, "order.paid", payment),
    )

    assert a.status_code == b.status_code == 200
    assert await count(WebhookEvent) == 2
    assert len(await payments_of(order.id)) == 1
    assert await tier_counts(tier) == (3, 3)
    assert await order_status(order.id) == OrderStatus.PAID
    assert refunds == []  # the repeat is recognised, not mistaken for a second payment


async def test_payment_failed_is_only_recorded(server: AsyncClient) -> None:
    order, tier, rzp_order = await pending_order(1)
    failed = payment_entity(
        order,
        rzp_order,
        status="failed",
        captured=False,
        error_code="BAD_REQUEST_ERROR",
        error_description="Payment failed because the card was declined.",
    )

    assert (await send_webhook(server, "payment.failed", failed)).status_code == 200

    assert await order_status(order.id) == OrderStatus.PENDING_PAYMENT
    assert await tier_counts(tier) == (1, 0)
    (row,) = await payments_of(order.id)
    assert (row.status, row.error_code) == ("failed", "BAD_REQUEST_ERROR")

    # Razorpay may capture the same payment later (a UPI retry): it upgrades, never down.
    captured = {**failed, "status": "captured", "captured": True}
    assert (await send_webhook(server, "payment.captured", captured)).status_code == 200
    assert await order_status(order.id) == OrderStatus.PAID
    late_failure = await send_webhook(server, "payment.failed", failed)
    assert late_failure.status_code == 200
    assert (await payments_of(order.id))[0].status == "captured"


async def test_webhook_skips_the_origin_check_but_other_posts_do_not(
    server: AsyncClient,
) -> None:
    order, _, rzp_order = await pending_order(1)
    assert (
        await send_webhook(server, "payment.captured", payment_entity(order, rzp_order))
    ).is_success
    # The same Origin-less client is refused anywhere else.
    resp = await server.post("/api/payments/verify", json={})
    assert resp.status_code == 403


async def test_webhook_for_an_unknown_order_is_acknowledged_and_ignored(
    server: AsyncClient,
) -> None:
    order, tier, _ = await pending_order(1)
    stranger = payment_entity(order, "order_not_ours")
    assert (await send_webhook(server, "payment.captured", stranger)).status_code == 200
    assert await count(Payment) == 0
    assert await tier_counts(tier) == (1, 0)


# --- Amount checks ------------------------------------------------------------------------


@pytest.mark.parametrize("change", [{"amount": 100}, {"currency": "USD"}])
async def test_amount_or_currency_mismatch_never_confirms(
    server: AsyncClient, change: dict[str, Any]
) -> None:
    order, tier, rzp_order = await pending_order(2)
    payment = payment_entity(order, rzp_order, **change)

    assert (await send_webhook(server, "payment.captured", payment)).status_code == 200

    assert await order_status(order.id) == OrderStatus.PENDING_PAYMENT
    assert await tier_counts(tier) == (2, 0)
    (row,) = await payments_of(order.id)
    assert row.status == "captured"
    assert row.review_note is not None  # flagged for manual review


# --- Verify endpoint ----------------------------------------------------------------------


async def _buyer_with_order(
    make_client: ClientFactory, quantity: int = 2
) -> tuple[AsyncClient, Order, TicketTier, str]:
    client = await make_client("buyer")
    me = (await client.get("/api/auth/me")).json()
    order, tier, rzp_order = await pending_order(quantity, user_id=uuid.UUID(me["id"]))
    return client, order, tier, rzp_order


async def test_verify_confirms_a_captured_payment(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order, tier, rzp_order = await _buyer_with_order(make_client)
    payment = payment_entity(order, rzp_order)
    rzp.get(f"/payments/{payment['id']}").respond(json=payment)

    resp = await client.post(
        "/api/payments/verify",
        json={
            "razorpay_order_id": rzp_order,
            "razorpay_payment_id": payment["id"],
            "razorpay_signature": checkout_signature(rzp_order, payment["id"]),
        },
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "paid"
    assert await tier_counts(tier) == (2, 2)


async def test_verify_refuses_a_bad_signature(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order, _, rzp_order = await _buyer_with_order(make_client)
    fetch = rzp.get(url__regex=r"/payments/.*").respond(json={})

    resp = await client.post(
        "/api/payments/verify",
        json={
            "razorpay_order_id": rzp_order,
            "razorpay_payment_id": "pay_forged",
            "razorpay_signature": checkout_signature(rzp_order, "pay_forged", "guess"),
        },
    )

    assert resp.status_code == 400
    assert not fetch.called  # nothing is trusted, or fetched, before the signature checks
    assert await order_status(order.id) == OrderStatus.PENDING_PAYMENT


async def test_verify_leaves_an_uncaptured_payment_processing(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order, tier, rzp_order = await _buyer_with_order(make_client)
    payment = payment_entity(order, rzp_order, status="authorized", captured=False)
    rzp.get(f"/payments/{payment['id']}").respond(json=payment)

    resp = await client.post(
        "/api/payments/verify",
        json={
            "razorpay_order_id": rzp_order,
            "razorpay_payment_id": payment["id"],
            "razorpay_signature": checkout_signature(rzp_order, payment["id"]),
        },
    )

    assert resp.status_code == 200
    assert resp.json()["status"] == "processing"
    assert await order_status(order.id) == OrderStatus.PENDING_PAYMENT
    assert await tier_counts(tier) == (2, 0)


async def test_verify_refuses_a_payment_of_another_razorpay_order(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order, tier, rzp_order = await _buyer_with_order(make_client)
    payment = payment_entity(order, "order_someone_elses")
    rzp.get(f"/payments/{payment['id']}").respond(json=payment)

    resp = await client.post(
        "/api/payments/verify",
        json={
            "razorpay_order_id": rzp_order,
            "razorpay_payment_id": payment["id"],
            "razorpay_signature": checkout_signature(rzp_order, payment["id"]),
        },
    )

    assert resp.status_code == 400
    assert await tier_counts(tier) == (2, 0)
    assert await count(Payment) == 0


async def test_verify_only_for_your_own_order(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    _, _, _, rzp_order = await _buyer_with_order(make_client)
    stranger = await make_client("buyer")
    resp = await stranger.post(
        "/api/payments/verify",
        json={
            "razorpay_order_id": rzp_order,
            "razorpay_payment_id": "pay_x",
            "razorpay_signature": checkout_signature(rzp_order, "pay_x"),
        },
    )
    assert resp.status_code == 404


# --- Exactly once under concurrency -------------------------------------------------------


async def _by_webhook(raw: bytes, signature: str) -> None:
    async with SessionLocal() as db:
        await payments.handle_webhook(db, raw, signature, f"evt_{uuid.uuid4().hex}", now=NOW)


async def _by_verify(user_id: uuid.UUID, verify: VerifyIn) -> None:
    async with SessionLocal() as db:
        await payments.verify(db, user_id, verify, now=NOW)


async def _by_cron() -> None:
    async with SessionLocal() as db:
        await payments.reconcile(db, now=soon(minutes=3))


async def test_webhook_verify_and_cron_at_once_confirm_exactly_once(
    rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    for _ in range(5):
        order, tier, rzp_order = await pending_order(2)
        payment = payment_entity(order, rzp_order)
        rzp.get(f"/payments/{payment['id']}").respond(json=payment)
        rzp.get(f"/orders/{rzp_order}/payments").respond(
            json={"entity": "collection", "count": 1, "items": [payment]}
        )
        raw, signature = signed(webhook_payload("payment.captured", payment))
        verify = VerifyIn(
            razorpay_order_id=rzp_order,
            razorpay_payment_id=payment["id"],
            razorpay_signature=checkout_signature(rzp_order, payment["id"]),
        )

        await asyncio.gather(
            _by_webhook(raw, signature),
            _by_verify(order.user_id, verify),
            _by_cron(),
            _by_webhook(raw, signature),
        )

        assert await order_status(order.id) == OrderStatus.PAID
        assert await tier_counts(tier) == (2, 2)
        assert len(await payments_of(order.id)) == 1
    assert refunds == []


# --- Late payments (D-044) ----------------------------------------------------------------


async def test_late_payment_retakes_free_seats(server: AsyncClient) -> None:
    order, tier, rzp_order = await pending_order(2)
    await expire(order)
    assert await tier_counts(tier) == (0, 0)

    assert (
        await send_webhook(server, "payment.captured", payment_entity(order, rzp_order))
    ).is_success

    assert await order_status(order.id) == OrderStatus.PAID
    assert await tier_counts(tier) == (2, 2)


async def test_late_payment_keeps_its_promo_even_if_the_code_is_now_off(
    server: AsyncClient,
) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    promo = await make_promo(event, max_uses=5)
    (user,) = await make_users(1)
    order = await hold(user, body(event, [(tier, 1)], promo="SAVE10"))
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(razorpay_order_id="order_p")
        )
        await db.commit()
    await expire(order)
    async with SessionLocal() as db:
        await db.execute(
            update(type(promo)).where(type(promo).id == promo.id).values(is_active=False)
        )
        await db.commit()

    paid = payment_entity(order, "order_p")
    assert (await send_webhook(server, "payment.captured", paid)).is_success

    assert await order_status(order.id) == OrderStatus.PAID
    async with SessionLocal() as db:
        used = await db.scalar(select(type(promo).used_count).where(type(promo).id == promo.id))
    assert used == 1


async def test_late_payment_when_sold_out_is_refunded(
    server: AsyncClient, rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    order, tier, rzp_order = await pending_order(2, tier_quantity=2)
    await expire(order)
    event_slug = await _slug_of(order.event_id)
    (someone_else,) = await make_users(1)
    await hold(someone_else, body(await _event(event_slug), [(tier, 2)]))
    payment = payment_entity(order, rzp_order)

    assert (await send_webhook(server, "payment.captured", payment)).is_success

    assert await order_status(order.id) == OrderStatus.REFUND_PENDING
    assert await tier_counts(tier) == (2, 0)  # the other buyer's hold, nothing sold
    (row,) = await payments_of(order.id)
    assert refunds == [row.id]

    refund = rzp.post(f"/payments/{payment['id']}/refund").respond(
        json={
            "id": "rfnd_1",
            "entity": "refund",
            "status": "processed",
            "amount": order.total_paise,
        }
    )
    await jobs.refund_payment({}, row.id)
    await jobs.refund_payment({}, row.id)  # a repeated job does nothing more

    assert refund.call_count == 1
    sent = refund.calls[0].request
    assert sent.headers["X-Refund-Idempotency"]  # Razorpay's refund idempotency header
    assert await order_status(order.id) == OrderStatus.REFUNDED
    (row,) = await payments_of(order.id)
    assert (row.status, row.refund_id) == ("refunded", "rfnd_1")
    assert row.refunded_at is not None


async def test_late_payment_retakes_all_tiers_or_none(
    server: AsyncClient, refunds: list[uuid.UUID]
) -> None:
    event, (plenty, scarce) = await make_event(tiers=[{"quantity": 10}, {"quantity": 1}])
    (buyer, other) = await make_users(2)
    order = await hold(buyer, body(event, [(plenty, 2), (scarce, 1)]))
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(razorpay_order_id="order_two")
        )
        await db.commit()
    await expire(order)
    await hold(other, body(event, [(scarce, 1)]))

    assert (
        await send_webhook(server, "payment.captured", payment_entity(order, "order_two"))
    ).is_success

    assert await order_status(order.id) == OrderStatus.REFUND_PENDING
    assert await tier_counts(plenty) == (0, 0)  # the tier that had room was given back too
    assert await tier_counts(scarce) == (1, 0)
    assert len(refunds) == 1


async def test_payment_for_a_cancelled_event_is_refunded(
    server: AsyncClient, rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    order, tier, rzp_order = await pending_order(2)
    async with SessionLocal() as db:
        event = await db.get(Event, order.event_id)
        assert event is not None
        event.status = EventStatus.CANCELLED
        await booking.release_event_holds(db, event.id)
        await db.commit()
    payment = payment_entity(order, rzp_order)

    assert (await send_webhook(server, "payment.captured", payment)).is_success

    assert await order_status(order.id) == OrderStatus.REFUND_PENDING
    assert await tier_counts(tier) == (0, 0)
    rzp.post(f"/payments/{payment['id']}/refund").respond(
        json={"id": "rfnd_2", "status": "pending"}
    )
    await jobs.refund_payment({}, refunds[0])
    assert await order_status(order.id) == OrderStatus.REFUNDED


async def test_a_second_payment_for_a_paid_order_is_refunded(
    server: AsyncClient, refunds: list[uuid.UUID]
) -> None:
    order, tier, rzp_order = await pending_order(1)
    first = payment_entity(order, rzp_order)
    second = payment_entity(order, rzp_order)
    assert (await send_webhook(server, "payment.captured", first)).is_success
    assert (await send_webhook(server, "payment.captured", second)).is_success

    assert await order_status(order.id) == OrderStatus.PAID
    assert await tier_counts(tier) == (1, 1)
    rows = {p.razorpay_payment_id: p for p in await payments_of(order.id)}
    assert refunds == [rows[second["id"]].id]
    assert rows[first["id"]].refund_requested_at is None


async def test_reconcile_retries_a_refund_whose_job_was_lost(
    server: AsyncClient, rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    order, _, rzp_order = await pending_order(1, tier_quantity=1)
    await expire(order)
    (other,) = await make_users(1)
    await hold(other, body(await _event(await _slug_of(order.event_id)), [(await _tier(order), 1)]))
    payment = payment_entity(order, rzp_order)
    assert (await send_webhook(server, "payment.captured", payment)).is_success
    refunds.clear()  # pretend the job never reached the worker

    refund = rzp.post(f"/payments/{payment['id']}/refund").respond(json={"id": "rfnd_3"})
    rzp.get(url__regex=r"/orders/.*/payments").respond(json={"count": 0, "items": []})
    async with SessionLocal() as db:
        await payments.reconcile(db, now=soon(minutes=30))

    assert refunds  # re-queued
    await jobs.refund_payment({}, refunds[0])
    assert refund.called
    assert await order_status(order.id) == OrderStatus.REFUNDED


async def _slug_of(event_id: uuid.UUID) -> str:
    async with SessionLocal() as db:
        slug = await db.scalar(select(Event.slug).where(Event.id == event_id))
    assert slug is not None
    return slug


async def _event(slug: str) -> Event:
    async with SessionLocal() as db:
        event = await db.scalar(select(Event).where(Event.slug == slug))
    assert event is not None
    return event


async def _tier(order: Order) -> TicketTier:
    async with SessionLocal() as db:
        tier = await db.scalar(select(TicketTier).where(TicketTier.event_id == order.event_id))
    assert tier is not None
    return tier


# --- Pay endpoint (D-043) -----------------------------------------------------------------


async def _buyer_hold(make_client: ClientFactory) -> tuple[AsyncClient, dict[str, Any]]:
    organiser_free_event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    client = await make_client("buyer")
    resp = await client.post(
        "/api/checkout/holds",
        json={
            "event_slug": organiser_free_event.slug,
            "items": [{"tier_id": str(tier.id), "quantity": 2}],
        },
        headers={"Idempotency-Key": uuid.uuid4().hex},
    )
    assert resp.status_code == 201, resp.text
    return client, resp.json()


async def test_pay_creates_one_razorpay_order_and_reuses_it(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order = await _buyer_hold(make_client)
    create = rzp.post("/orders").respond(
        json={
            "id": "order_abc123",
            "entity": "order",
            "amount": order["total_paise"],
            "currency": "INR",
            "status": "created",
        }
    )

    first = await client.post(f"/api/orders/{order['id']}/pay")
    again = await client.post(f"/api/orders/{order['id']}/pay")

    assert first.status_code == again.status_code == 200, first.text
    assert create.call_count == 1
    sent = json.loads(create.calls[0].request.content)
    assert sent["amount"] == order["total_paise"]
    assert sent["currency"] == "INR"
    assert sent["receipt"] == order["id"]
    assert sent["notes"]["order_id"] == order["id"]
    assert create.calls[0].request.headers["Authorization"].startswith("Basic ")

    options = first.json()
    assert options["razorpay_order_id"] == again.json()["razorpay_order_id"] == "order_abc123"
    assert options["key_id"] == get_settings().razorpay_key_id
    assert options["amount"] == order["total_paise"]
    assert options["currency"] == "INR"
    assert options["name"] == "Pravesh"
    assert options["description"] == "Stand-up Night"
    assert options["prefill"]["email"].endswith("@example.com")
    assert options["prefill"]["name"] == "Buyer"
    assert 590 <= options["timeout"] <= 600  # seconds left on a 10-minute hold
    assert "secret" not in json.dumps(options).lower()


async def test_pay_refuses_expired_holds_and_the_last_30_seconds(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order = await _buyer_hold(make_client)
    create = rzp.post("/orders").respond(json={"id": "order_late"})
    order_id = uuid.UUID(order["id"])

    async def leave(seconds: int) -> None:
        async with SessionLocal() as db:
            await db.execute(
                update(Order)
                .where(Order.id == order_id)
                .values(hold_expires_at=func.now() + timedelta(seconds=seconds))
            )
            await db.commit()

    await leave(20)
    resp = await client.post(f"/api/orders/{order_id}/pay")
    assert resp.status_code == 409
    assert "less than 30 seconds" in resp.json()["detail"]

    await leave(-5)
    resp = await client.post(f"/api/orders/{order_id}/pay")
    assert resp.status_code == 409
    assert "expired" in resp.json()["detail"]
    assert not create.called


async def test_pay_is_only_for_your_own_hold(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    _, order = await _buyer_hold(make_client)
    stranger = await make_client("buyer")
    assert (await stranger.post(f"/api/orders/{order['id']}/pay")).status_code == 404


async def test_pay_reports_razorpay_being_down(
    make_client: ClientFactory, rzp: respx.MockRouter
) -> None:
    client, order = await _buyer_hold(make_client)
    rzp.post("/orders").respond(status_code=500, json={"error": {"description": "oops"}})
    resp = await client.post(f"/api/orders/{order['id']}/pay")
    assert resp.status_code == 502
    async with SessionLocal() as db:
        stored = await db.scalar(
            select(Order.razorpay_order_id).where(Order.id == uuid.UUID(order["id"]))
        )
    assert stored is None  # a later try starts again


# --- Reconcile cron -----------------------------------------------------------------------


async def test_reconcile_confirms_a_payment_whose_webhook_never_came(
    rzp: respx.MockRouter,
) -> None:
    order, tier, rzp_order = await pending_order(2)
    payment = payment_entity(order, rzp_order)
    listing = rzp.get(f"/orders/{rzp_order}/payments").respond(
        json={"entity": "collection", "count": 1, "items": [payment]}
    )

    async with SessionLocal() as db:
        assert await payments.reconcile(db, now=soon(seconds=30)) == 0
    assert not listing.called  # too young: the webhook usually arrives first

    async with SessionLocal() as db:
        assert await payments.reconcile(db, now=soon(minutes=3)) == 1

    assert await order_status(order.id) == OrderStatus.PAID
    assert await tier_counts(tier) == (2, 2)


async def test_reconcile_job_runs(rzp: respx.MockRouter) -> None:
    order, _, rzp_order = await pending_order(1)
    async with SessionLocal() as db:
        await db.execute(
            update(Order)
            .where(Order.id == order.id)
            .values(created_at=func.now() - timedelta(minutes=5))
        )
        await db.commit()
    rzp.get(f"/orders/{rzp_order}/payments").respond(
        json={"count": 1, "items": [payment_entity(order, rzp_order)]}
    )
    await jobs.reconcile_payments({})
    assert await order_status(order.id) == OrderStatus.PAID


# --- Settings (D-045) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    "keys",
    [
        {"razorpay_key_id": "rzp_live_abc", "razorpay_key_secret": "s"},
        {"razorpay_key_id": "", "razorpay_key_secret": "only-a-secret"},
        {"razorpay_key_id": "", "razorpay_webhook_secret": "only-a-webhook-secret"},
    ],
)
def test_startup_refuses_anything_but_test_keys(keys: dict[str, str]) -> None:
    with pytest.raises(ValidationError, match="test mode"):
        Settings(_env_file=None, **keys)  # type: ignore[arg-type]


def test_test_keys_and_no_keys_are_fine() -> None:
    assert not Settings(
        _env_file=None,
        razorpay_key_id="",
        razorpay_key_secret="",
        razorpay_webhook_secret="",
    ).razorpay_enabled
    assert Settings(
        _env_file=None,
        razorpay_key_id="rzp_test_abc",
        razorpay_key_secret="s",
    ).razorpay_enabled


@pytest.fixture
def no_razorpay_keys(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    for name in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET"):
        monkeypatch.setenv(name, "")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


async def test_missing_keys_give_a_clear_error(
    make_client: ClientFactory, server: AsyncClient, no_razorpay_keys: None
) -> None:
    client, order = await _buyer_hold(make_client)

    pay = await client.post(f"/api/orders/{order['id']}/pay")
    assert pay.status_code == 503
    assert pay.json()["detail"] == "Payments aren't set up yet."
    assert pay.json()["code"] == "payments_not_configured"

    hook = await server.post(
        "/api/payments/webhook", content=b"{}", headers={"X-Razorpay-Signature": "x"}
    )
    assert hook.status_code == 503
