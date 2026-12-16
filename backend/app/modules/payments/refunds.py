"""Refunds decided by people (Milestone 9, D-061, D-062), in plain steps.

An organiser (or admin) refunds one paid order, or cancels the event (everyone is refunded):
1. In ONE transaction, with booking's lock order (the event row shared, then the order):
   - only a paid order goes on; a second click finds it refund_pending and is refused,
   - the order becomes refund_pending, with who and why,
   - its tickets become void at once, so they can't get in at the door,
   - before the event starts, its seats go back on sale; its promo use goes back only if it
     was counted (D-046),
   - its captured payment is marked "refund requested", and the refund email is queued.
2. After the commit the refund job is queued: it calls Razorpay's Refunds API (with the
   idempotency header) and marks the payment and the order refunded (`service.refund`).
3. Razorpay's refund webhooks then say processed or failed (`service.apply_refund_event`). A
   failed refund waits for "Retry refund", which tries again with a new idempotency key.
"""

import logging
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.modules import notify, tickets
from app.modules.booking import settlement
from app.modules.booking.settlement import OrderStatus
from app.modules.events import inventory
from app.modules.events.timeutil import now_utc
from app.modules.payments import service
from app.modules.payments.models import Payment, PaymentStatus, RefundReason

logger = logging.getLogger(__name__)

ORDER_NOT_FOUND = "Order not found."
CANCELLED_REASON = "Event cancelled"


@dataclass(frozen=True)
class RefundStarted:
    order_id: uuid.UUID
    status: OrderStatus
    tickets_voided: int
    seats_returned: bool
    promo_returned: bool
    payment_ids: tuple[uuid.UUID, ...]


async def _request(
    db: AsyncSession,
    order: settlement.Order,
    reason: RefundReason,
    now: datetime,
) -> list[tuple[uuid.UUID, int]]:
    """Mark the order's captured, accepted payment(s) "refund requested". Returns (payment id,
    amount) for each. Payments held for review (wrong amount) or already being refunded are
    left alone."""
    rows = await db.execute(
        update(Payment)
        .where(
            Payment.order_id == order.id,
            Payment.status == PaymentStatus.CAPTURED,
            Payment.refund_requested_at.is_(None),
            Payment.review_note.is_(None),
        )
        .values(refund_requested_at=now, refund_reason=reason)
        .returning(Payment.id, Payment.amount_paise)
    )
    return [(payment_id, amount) for payment_id, amount in rows]


async def refund_order(
    db: AsyncSession,
    *,
    event_id: uuid.UUID,
    order_id: uuid.UUID,
    by: uuid.UUID,
    reason: str,
    event_starts_at: datetime,
    now: datetime,
) -> RefundStarted:
    """Start the full refund of one paid order (D-061) and commit. The caller has checked
    that `by` may manage the event. Then call `after_commit`."""
    try:
        exists = await db.scalar(
            select(settlement.Order.id).where(
                settlement.Order.id == order_id, settlement.Order.event_id == event_id
            )
        )
        if exists is None:
            raise NotFoundError(ORDER_NOT_FOUND)
        order = (await settlement.lock_for_settlement(db, order_id)).order
        if order.status in (OrderStatus.REFUND_PENDING, OrderStatus.REFUNDED):
            raise ConflictError("This order is already being refunded or was refunded.")
        if order.status != OrderStatus.PAID:
            raise ConflictError("Only paid orders can be refunded.")

        started = await settlement.start_refund(
            db,
            order,
            reason=reason,
            by=by,
            now=now,
            return_seats=now < event_starts_at,
            return_promo=True,
        )
        voided = await tickets.void_order_tickets(
            db, order.id, reason=tickets.VoidReason.ORGANISER_REFUND
        )
        requested = await _request(db, order, RefundReason.ORGANISER_REFUND, now)
        if not requested:
            # Every paid order has the captured payment that paid it; if not, a person looks.
            logger.error("order %s is paid but has no refundable payment", order.id)
            raise ConflictError("This order has no payment we can refund. Contact support.")
        for payment_id, amount in requested:
            await service.queue_refund_notice(
                db, order, payment_id, amount, "organiser_refund", note=reason
            )
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    logger.info("order %s: refund started by user %s", order_id, by)
    return RefundStarted(
        order_id=order_id,
        status=OrderStatus.REFUND_PENDING,
        tickets_voided=voided,
        seats_returned=started.seats_returned,
        promo_returned=started.promo_returned,
        payment_ids=tuple(p for p, _ in requested),
    )


async def retry_refund(
    db: AsyncSession, *, event_id: uuid.UUID, order_id: uuid.UUID, now: datetime
) -> tuple[uuid.UUID, ...]:
    """Try a failed refund again (D-061): back to "refund requested" with the next attempt
    number, so the job uses a new idempotency key. Commits; then call `after_commit`."""
    try:
        order = await settlement.lock_order(db, order_id)
        if order is None or order.event_id != event_id:
            raise NotFoundError(ORDER_NOT_FOUND)
        rows = await db.execute(
            update(Payment)
            .where(Payment.order_id == order_id, Payment.status == PaymentStatus.REFUND_FAILED)
            .values(
                status=PaymentStatus.CAPTURED,
                refund_attempts=Payment.refund_attempts + 1,
                refund_requested_at=now,
                refund_id=None,
                refund_status=None,
                refund_failed_at=None,
            )
            .returning(Payment.id)
        )
        payment_ids = tuple(rows.scalars().all())
        if not payment_ids:
            raise ConflictError("There's no failed refund to retry on this order.")
        await db.commit()
    except Exception:
        await db.rollback()
        raise
    logger.info("order %s: refund retried (%d payments)", order_id, len(payment_ids))
    return payment_ids


async def after_commit(db: AsyncSession, payment_ids: tuple[uuid.UUID, ...]) -> None:
    """Queue the refund jobs and send the emails of a committed refund decision."""
    await notify.send_soon(db)
    for payment_id in payment_ids:
        await service.enqueue_refund(payment_id)


# --- Cancelling an event refunds everyone (D-062) ----------------------------------------


async def refund_event_orders(db: AsyncSession, event_id: uuid.UUID) -> int:
    """Every paid order of a cancelled event starts its refund, in the cancelling
    transaction (a cancel hook). Tickets are voided by the tickets module's own hook. Running
    it again finds no paid orders, so it changes nothing. Returns how many orders."""
    now = now_utc()
    orders = await settlement.lock_paid_orders(db, event_id)
    for order in orders:
        await settlement.start_refund(
            db,
            order,
            reason=CANCELLED_REASON,
            by=None,
            now=now,
            return_seats=False,  # the event won't happen: nothing to sell again
            return_promo=False,
        )
        for payment_id, amount in await _request(db, order, RefundReason.EVENT_CANCELLED, now):
            await service.queue_refund_notice(
                db, order, payment_id, amount, "event_cancelled_refund"
            )
    if orders:
        logger.info("event %s cancelled: %d paid orders are being refunded", event_id, len(orders))
    return len(orders)


async def queue_event_refunds(db: AsyncSession, event_id: uuid.UUID) -> None:
    """After the cancellation committed: one refund job per payment still to refund, and the
    refund emails. Idempotent (ARQ's job id is refund:<payment id>), and the reconcile cron
    re-queues anything this misses."""
    await notify.send_soon(db)
    payment_ids = list((await db.scalars(_pending_refunds_of_event(event_id))).all())
    await db.commit()  # end the read
    for payment_id in payment_ids:
        await service.enqueue_refund(payment_id)


def _pending_refunds_of_event(event_id: uuid.UUID) -> Select[uuid.UUID]:
    eo = settlement.event_orders().subquery("eo")
    return (
        select(Payment.id)
        .join(eo, eo.c.order_id == Payment.order_id)
        .where(
            eo.c.event_id == event_id,
            Payment.refund_requested_at.is_not(None),
            Payment.refunded_at.is_(None),
            Payment.status != PaymentStatus.REFUND_FAILED,
        )
        .order_by(Payment.id)
    )


inventory.on_event_cancelled(refund_event_orders)
inventory.after_event_cancelled(queue_event_refunds)
