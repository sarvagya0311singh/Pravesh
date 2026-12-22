"""Tickets (Milestone 7): issued when an order is paid, voided on refund or event
cancellation, signed QR tokens, and the buyer's ticket API (D-048, D-049).

Razorpay is faked with respx exactly as in test_payments; payments are applied through the
real `apply_payment`, so these tests prove the tickets come from the payment transaction.
"""

import asyncio
import base64
import re
import uuid
from datetime import timedelta
from typing import Any

import pytest
import respx
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from httpx import AsyncClient
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.modules.booking import settlement
from app.modules.booking.models import Order, OrderStatus
from app.modules.events import inventory
from app.modules.events import service as events_service
from app.modules.events.models import Event
from app.modules.notify.models import Notification
from app.modules.payments import service as payments
from app.modules.payments.models import Payment
from app.modules.payments.razorpay import RazorpayPayment
from app.modules.payments.schemas import VerifyIn
from app.modules.tickets import codes, signing
from app.modules.tickets import service as tickets
from app.modules.tickets.models import Ticket, TicketStatus
from tests.conftest import ClientFactory
from tests.test_booking import NOW, body, hold, make_event, make_users
from tests.test_payments import (
    _by_cron,
    _by_verify,
    _by_webhook,
    checkout_signature,
    expire,
    order_status,
    payment_entity,
    pending_order,
    send_webhook,
    signed,
    webhook_payload,
)

CROCKFORD = re.compile(r"^[0-9A-HJKMNP-TV-Z]{8}$")


# --- Helpers ------------------------------------------------------------------------------


async def tickets_of(order_id: uuid.UUID) -> list[Ticket]:
    async with SessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Ticket).where(Ticket.order_id == order_id).order_by(Ticket.code)
                )
            ).all()
        )


async def notifications_for(ref_id: uuid.UUID) -> list[Notification]:
    async with SessionLocal() as db:
        return list(
            (await db.scalars(select(Notification).where(Notification.ref_id == ref_id))).all()
        )


async def pay(order: Order, rzp_order: str, **over: Any) -> None:
    """Apply a captured payment for the order, as the webhook would."""
    entity = payment_entity(order, rzp_order, **over)
    async with SessionLocal() as db:
        await payments.apply_payment(db, RazorpayPayment.from_entity(entity), now=NOW)
        await db.commit()


async def paid_order(
    quantity: int = 2, *, user_id: uuid.UUID | None = None
) -> tuple[Order, list[Ticket]]:
    order, _, rzp_order = await pending_order(quantity, user_id=user_id)
    await pay(order, rzp_order)
    return order, await tickets_of(order.id)


async def user_id_of(client: AsyncClient) -> uuid.UUID:
    resp = await client.get("/api/auth/me")
    assert resp.status_code == 200
    return uuid.UUID(resp.json()["id"])


# --- Issuing ------------------------------------------------------------------------------


async def test_paying_issues_one_valid_ticket_per_seat_with_unique_codes(
    server: AsyncClient,
) -> None:
    event, (general, vip) = await make_event(tiers=[{"quantity": 10}, {"quantity": 5}])
    (user_id,) = await make_users(1)
    order = await hold(user_id, body(event, [(general, 2), (vip, 1)]))
    rzp_order = f"order_{uuid.uuid4().hex[:14]}"
    async with SessionLocal() as db:
        await db.execute(
            update(Order).where(Order.id == order.id).values(razorpay_order_id=rzp_order)
        )
        await db.commit()

    resp = await send_webhook(server, "payment.captured", payment_entity(order, rzp_order))
    assert resp.status_code == 200

    issued = await tickets_of(order.id)
    assert len(issued) == 3
    assert {t.status for t in issued} == {TicketStatus.VALID}
    assert all(CROCKFORD.match(t.code) for t in issued)
    assert len({t.code for t in issued}) == 3
    assert {(t.event_id, t.user_id) for t in issued} == {(event.id, user_id)}
    assert sorted(t.tier_name for t in issued) == ["Tier 0", "Tier 0", "Tier 1"]
    assert sorted((str(t.tier_id), t.seat_number) for t in issued) == sorted(
        [(str(general.id), 1), (str(general.id), 2), (str(vip.id), 1)]
    )
    assert all(t.issued_at is not None for t in issued)


async def test_an_unpaid_or_failed_payment_issues_no_tickets(server: AsyncClient) -> None:
    order, _, rzp_order = await pending_order(2)
    await send_webhook(server, "payment.failed", payment_entity(order, rzp_order, status="failed"))
    assert await tickets_of(order.id) == []
    assert await notifications_for(order.id) == []


async def test_concurrent_confirmations_issue_the_tickets_and_the_email_once(
    rzp: respx.MockRouter, refunds: list[uuid.UUID]
) -> None:
    for _ in range(3):
        order, _, rzp_order = await pending_order(3)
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

        assert len(await tickets_of(order.id)) == 3
        (note,) = await notifications_for(order.id)
        assert note.kind == "ticket_confirmation"
    assert refunds == []


async def test_issuing_again_for_the_same_order_adds_nothing() -> None:
    order, first = await paid_order(2)
    async with SessionLocal() as db:
        locked = await settlement.lock_for_settlement(db, order.id)
        again = await tickets.issue_for_order(db, payments.paid_order(locked.order))
        await db.commit()
    assert sorted(t.id for t in again) == sorted(t.id for t in first)
    assert len(await tickets_of(order.id)) == 2


async def test_a_late_payment_that_retakes_its_seats_gets_tickets(server: AsyncClient) -> None:
    order, _, rzp_order = await pending_order(2)
    await expire(order)
    await send_webhook(server, "payment.captured", payment_entity(order, rzp_order))
    assert await order_status(order.id) == OrderStatus.PAID
    assert len(await tickets_of(order.id)) == 2


async def test_a_refunded_late_payment_gets_no_tickets_and_a_refund_notice(
    server: AsyncClient, refunds: list[uuid.UUID]
) -> None:
    order, _, rzp_order = await pending_order(2, tier_quantity=2)
    await expire(order)
    event_id = order.event_id
    async with SessionLocal() as db:
        event = await db.get(Event, event_id)
        assert event is not None
        await events_service.cancel_event(db, event)
        await db.commit()

    await send_webhook(server, "payment.captured", payment_entity(order, rzp_order))

    assert await order_status(order.id) == OrderStatus.REFUND_PENDING
    assert await tickets_of(order.id) == []
    (payment_id,) = refunds
    (note,) = await notifications_for(payment_id)
    assert note.kind == "refund_notice"
    assert note.payload is not None
    assert note.payload["amount_paise"] == order.total_paise
    assert note.payload["reason"] == "event_cancelled"


async def test_a_second_payment_keeps_the_tickets_and_sends_a_refund_notice(
    server: AsyncClient, refunds: list[uuid.UUID]
) -> None:
    order, first = await paid_order(2)
    rzp_order = (await _order(order.id)).razorpay_order_id
    assert rzp_order is not None

    await send_webhook(server, "payment.captured", payment_entity(order, rzp_order))

    assert len(refunds) == 1
    after = await tickets_of(order.id)
    assert [t.id for t in after] == [t.id for t in first]
    assert {t.status for t in after} == {TicketStatus.VALID}
    (note,) = await notifications_for(refunds[0])
    assert note.payload is not None and note.payload["reason"] == "extra_payment"


async def _order(order_id: uuid.UUID) -> Order:
    async with SessionLocal() as db:
        order = await db.get(Order, order_id)
        assert order is not None
        return order


# --- Voiding ------------------------------------------------------------------------------


async def test_cancelling_the_event_voids_its_tickets_in_the_same_transaction() -> None:
    order, _ = await paid_order(2)
    async with SessionLocal() as db:
        event = await db.get(Event, order.event_id)
        assert event is not None
        await events_service.cancel_event(db, event)
        await db.commit()

    voided = await tickets_of(order.id)
    assert {t.status for t in voided} == {TicketStatus.VOID}
    assert {t.void_reason for t in voided} == {"event_cancelled"}
    assert all(t.voided_at is not None for t in voided)


async def test_a_cancel_that_rolls_back_leaves_the_tickets_valid() -> None:
    order, _ = await paid_order(1)
    async with SessionLocal() as db:  # the cancel hooks run in the caller's transaction
        await inventory.run_cancel_hooks(db, order.event_id)
        await db.rollback()
    assert {t.status for t in await tickets_of(order.id)} == {TicketStatus.VALID}


async def test_refunding_an_order_voids_its_tickets() -> None:
    order, _ = await paid_order(2)
    async with SessionLocal() as db:
        assert await tickets.void_order_tickets(db, order.id, reason="refunded") == 2
        await db.commit()
    async with SessionLocal() as db:  # a second time changes nothing
        assert await tickets.void_order_tickets(db, order.id, reason="refunded") == 0
        await db.commit()
    assert {(t.status, t.void_reason) for t in await tickets_of(order.id)} == {
        (TicketStatus.VOID, "refunded")
    }


async def test_the_refund_job_voids_the_tickets_of_an_order_it_refunds(
    rzp: respx.MockRouter,
) -> None:
    """Milestone 9 will refund paid orders through the same job: when the order becomes
    refunded, its tickets become void in that same transaction (D-048)."""
    order, _ = await paid_order(2)
    async with SessionLocal() as db:
        payment = await db.scalar(select(Payment).where(Payment.order_id == order.id))
        assert payment is not None
        payment.refund_requested_at = NOW
        await db.execute(
            update(Order).where(Order.id == order.id).values(status=OrderStatus.REFUND_PENDING)
        )
        await db.commit()
        payment_id, rzp_payment_id = payment.id, payment.razorpay_payment_id
    rzp.post(f"/payments/{rzp_payment_id}/refund").respond(json={"id": "rfnd_m9"})

    async with SessionLocal() as db:
        assert await payments.refund(db, payment_id) is True

    assert await order_status(order.id) == OrderStatus.REFUNDED
    assert {(t.status, t.void_reason) for t in await tickets_of(order.id)} == {
        (TicketStatus.VOID, "refunded")
    }


def test_typed_codes_are_normalised() -> None:
    assert codes.normalise(" abcd-efgh ") == "ABCDEFGH"
    assert codes.normalise("O1IL-0000") == "01110000"
    assert codes.display("ABCDEFGH") == "ABCD-EFGH"


# --- QR token (D-049) ---------------------------------------------------------------------


def _raw(token: str) -> bytes:
    assert token.startswith("PV1.")
    data = token.removeprefix("PV1.")
    assert "=" not in data
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def _encode(raw: bytes) -> str:
    return "PV1." + base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def test_token_round_trip() -> None:
    ticket_id, event_id = uuid.uuid4(), uuid.uuid4()
    token = signing.sign_token(ticket_id, event_id)
    claims = signing.read_token(token, expected_event_id=event_id)
    assert (claims.ticket_id, claims.event_id, claims.key_id) == (ticket_id, event_id, 1)


def test_token_layout_holds_only_ids_and_the_signature() -> None:
    ticket_id, event_id = uuid.uuid4(), uuid.uuid4()
    raw = _raw(signing.sign_token(ticket_id, event_id))
    assert len(raw) == 1 + 1 + 16 + 16 + 64
    assert raw[0] == 1  # version
    assert raw[1] == get_settings().ticket_key_id
    assert raw[2:18] == ticket_id.bytes
    assert raw[18:34] == event_id.bytes


@pytest.mark.parametrize("position", [0, 1, 5, 20, 40, 97])
def test_a_tampered_token_fails(position: int) -> None:
    raw = bytearray(_raw(signing.sign_token(uuid.uuid4(), uuid.uuid4())))
    raw[position] ^= 0x01
    with pytest.raises(signing.InvalidToken):
        signing.read_token(_encode(bytes(raw)))


def test_a_token_for_another_event_fails() -> None:
    token = signing.sign_token(uuid.uuid4(), uuid.uuid4())
    with pytest.raises(signing.InvalidToken):
        signing.read_token(token, expected_event_id=uuid.uuid4())


def test_a_token_with_an_unknown_key_id_fails() -> None:
    raw = bytearray(_raw(signing.sign_token(uuid.uuid4(), uuid.uuid4())))
    raw[1] = 99
    with pytest.raises(signing.InvalidToken, match="key"):
        signing.read_token(_encode(bytes(raw)))


def test_a_token_signed_by_another_key_fails() -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    ticket_id, event_id = uuid.uuid4(), uuid.uuid4()
    body_ = bytes([1, 1]) + ticket_id.bytes + event_id.bytes
    forged = body_ + Ed25519PrivateKey.generate().sign(body_)
    with pytest.raises(signing.InvalidToken):
        signing.read_token(_encode(forged))


@pytest.mark.parametrize("text", ["", "PV1.", "PV2.abc", "hello", "PV1.!!!!", "PV1." + "A" * 40])
def test_garbage_is_not_a_token(text: str) -> None:
    with pytest.raises(signing.InvalidToken):
        signing.read_token(text)


async def test_tokens_contain_no_personal_data(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    me = (await buyer.get("/api/auth/me")).json()
    order, (ticket, *_) = await paid_order(1, user_id=uuid.UUID(me["id"]))
    resp = await buyer.get(f"/api/me/tickets/{ticket.id}")
    raw = _raw(resp.json()["qr"])
    for personal in (me["email"], me["name"], me["id"], str(order.id), ticket.code):
        assert personal.encode() not in raw
        assert personal.encode() not in resp.json()["qr"].encode()
    assert uuid.UUID(me["id"]).bytes not in raw
    assert order.id.bytes not in raw


def test_development_generates_a_local_key_once(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    key_file = tmp_path / "ticket-signing-key"
    monkeypatch.setenv("TICKET_SIGNING_KEY", "")
    monkeypatch.setenv("TICKET_KEY_FILE", str(key_file))
    monkeypatch.setenv("APP_ENV", "development")
    get_settings.cache_clear()
    signing.reset_keys()
    try:
        first = signing.sign_token(uuid.uuid4(), uuid.uuid4())
        assert key_file.exists()
        assert "generated a development ticket signing key" in caplog.text
        content = key_file.read_text()
        assert content.strip() not in caplog.text  # the private key is never logged
        signing.reset_keys()
        signing.read_token(first)  # the same key is read back from the file
        assert key_file.read_text() == content
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        signing.reset_keys()


def test_outside_development_a_missing_key_is_an_error(monkeypatch: pytest.MonkeyPatch) -> None:
    # Production already refuses to start without it (D-070, tests/test_config.py); the
    # signing code itself also refuses outside development (here: the e2e test mode).
    monkeypatch.setenv("TICKET_SIGNING_KEY", "")
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()
    signing.reset_keys()
    try:
        with pytest.raises(RuntimeError, match="TICKET_SIGNING_KEY"):
            signing.sign_token(uuid.uuid4(), uuid.uuid4())
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
        signing.reset_keys()


def test_new_key_prints_settings_lines() -> None:
    lines = signing.new_key_lines(key_id=3)
    assert lines[0].startswith("TICKET_SIGNING_KEY=")
    assert lines[1] == "TICKET_KEY_ID=3"
    key = lines[0].split("=", 1)[1]
    assert len(base64.urlsafe_b64decode(key)) == 32


# --- API ----------------------------------------------------------------------------------


async def test_public_keys_verify_a_ticket_token(make_client: ClientFactory) -> None:
    anon = await make_client("anon")
    resp = await anon.get("/api/tickets/public-keys")
    assert resp.status_code == 200
    (key,) = resp.json()["keys"]
    assert key["key_id"] == 1
    assert key["algorithm"] == "Ed25519"
    assert "private" not in resp.text.lower()

    public = Ed25519PublicKey.from_public_bytes(
        base64.urlsafe_b64decode(key["public_key"] + "=" * (-len(key["public_key"]) % 4))
    )
    raw = _raw(signing.sign_token(uuid.uuid4(), uuid.uuid4()))
    public.verify(raw[34:], raw[:34])  # raises if it doesn't match


async def test_my_tickets_are_grouped_by_event_upcoming_first(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    user_id = await user_id_of(buyer)
    later, _ = await paid_order(2, user_id=user_id)
    soonest, _ = await paid_order(1, user_id=user_id)
    async with SessionLocal() as db:  # make one event sooner and one already over
        await db.execute(
            update(Event)
            .where(Event.id == soonest.event_id)
            .values(starts_at=NOW + timedelta(days=1), ends_at=NOW + timedelta(days=1, hours=2))
        )
        await db.commit()
    past, _ = await paid_order(1, user_id=user_id)
    async with SessionLocal() as db:
        await db.execute(
            update(Event)
            .where(Event.id == past.event_id)
            .values(starts_at=NOW - timedelta(days=3), ends_at=NOW - timedelta(days=3, hours=-2))
        )
        await db.commit()
    other = await make_client("buyer")
    await paid_order(1, user_id=await user_id_of(other))

    resp = await buyer.get("/api/me/tickets")

    assert resp.status_code == 200
    groups = resp.json()["events"]
    assert [g["event"]["slug"] for g in groups] == [
        await _slug(soonest.event_id),
        await _slug(later.event_id),
        await _slug(past.event_id),
    ]
    assert [g["event"]["is_past"] for g in groups] == [False, False, True]
    assert [len(g["tickets"]) for g in groups] == [1, 2, 1]
    ticket = groups[1]["tickets"][0]
    assert re.match(r"^[0-9A-Z]{4}-[0-9A-Z]{4}$", ticket["code"])
    assert ticket["status"] == "valid"
    assert "qr" not in ticket  # the list doesn't carry tokens
    assert groups[0]["event"]["venue_name"] == "The Chuckle Cellar"


async def _slug(event_id: uuid.UUID) -> str:
    async with SessionLocal() as db:
        slug = await db.scalar(select(Event.slug).where(Event.id == event_id))
    assert slug is not None
    return slug


async def test_a_ticket_shows_its_qr_and_code_to_its_owner_only(
    make_client: ClientFactory,
) -> None:
    buyer = await make_client("buyer")
    stranger = await make_client("buyer")
    anon = await make_client("anon")
    _, (ticket, *_) = await paid_order(2, user_id=await user_id_of(buyer))

    resp = await buyer.get(f"/api/me/tickets/{ticket.id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["code"] == f"{ticket.code[:4]}-{ticket.code[4:]}"
    assert data["status"] == "valid"
    assert data["event"]["title"] == "Stand-up Night"
    claims = signing.read_token(data["qr"], expected_event_id=ticket.event_id)
    assert claims.ticket_id == ticket.id

    assert (await stranger.get(f"/api/me/tickets/{ticket.id}")).status_code == 404
    assert (await buyer.get(f"/api/me/tickets/{uuid.uuid4()}")).status_code == 404
    assert (await anon.get(f"/api/me/tickets/{ticket.id}")).status_code == 401
    assert (await anon.get("/api/me/tickets")).status_code == 401


async def test_a_void_ticket_shows_why_and_no_qr(make_client: ClientFactory) -> None:
    buyer = await make_client("buyer")
    order, (ticket, *_) = await paid_order(1, user_id=await user_id_of(buyer))
    async with SessionLocal() as db:
        event = await db.get(Event, order.event_id)
        assert event is not None
        await events_service.cancel_event(db, event)
        await db.commit()

    data = (await buyer.get(f"/api/me/tickets/{ticket.id}")).json()
    assert data["status"] == "void"
    assert data["void_reason"] == "event_cancelled"
    assert data["qr"] is None
    assert data["event"]["status"] == "cancelled"
