"""How an order gets paid (D-041 to D-044), in plain steps.

1. Pay (`start_payment`): the buyer's hold gets a Razorpay order (created once, then reused),
   and the browser opens Razorpay Checkout with it. Nothing is paid yet.
2. Razorpay tells us a payment happened, in up to three ways, all server-verified:
   - the webhook (signed with our webhook secret; deduplicated by its event id),
   - `verify`, called by the browser after Checkout: the checkout signature is checked, then
     the payment is fetched from Razorpay itself (the browser's word is never enough),
   - `reconcile`, a cron every 2 minutes that asks Razorpay about holds with a Razorpay
     order (it covers lost webhooks and local development without a public URL).
3. All three call `apply_payment`, which locks the order and decides once:
   - only a captured payment for our Razorpay order, for exactly the order total in INR,
     confirms anything; a wrong amount or currency is recorded for manual review,
   - a pending hold becomes paid (reserved seats become sold),
   - a hold that had already ended takes its seats again if it can; if not (sold out, or the
     event was cancelled) the order is marked refund_pending and a refund job is queued,
   - a payment seen before as captured changes nothing, so the second and third paths are
     harmless repeats.

Becoming paid issues the tickets and queues the confirmation email in the same transaction
(Milestone 7, D-048, D-050); deciding a refund queues the refund notice.

Slow work (refunds, emails) happens in ARQ jobs after the commit, never inside a webhook
request.
"""

import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import BadRequestError, ConflictError, NotFoundError, UpstreamError
from app.modules import notify, tickets
from app.modules.booking import settlement
from app.modules.booking.settlement import OrderStatus
from app.modules.events import inventory
from app.modules.payments import razorpay
from app.modules.payments.models import Payment, PaymentStatus, WebhookEvent
from app.modules.payments.razorpay import PaymentsNotSetUp, RazorpayPayment
from app.modules.payments.schemas import PayOut, Prefill, VerifyIn, VerifyOut

logger = logging.getLogger(__name__)

MIN_SECONDS_TO_PAY = 30  # D-043
RECONCILE_MIN_AGE = timedelta(minutes=2)  # D-041: give the webhook a head start
RECONCILE_ENDED_WITHIN = timedelta(minutes=60)
RECONCILE_BATCH = 50
PAYMENT_EVENTS = frozenset({"payment.captured", "order.paid", "payment.failed"})

COULD_NOT_VERIFY = "We couldn't verify this payment."


class Outcome(StrEnum):
    IGNORED = "ignored"  # not one of our orders, or not a payment event
    RECORDED = "recorded"  # not captured (yet): stored, nothing else
    PAID = "paid"
    ALREADY = "already_confirmed"
    REVIEW = "needs_review"  # captured but the amount or currency is wrong
    REFUND = "refund"  # money will go back (seats gone, event cancelled, extra payment)
    DUPLICATE = "duplicate"  # a webhook event id we've seen


@dataclass(frozen=True)
class Applied:
    outcome: Outcome
    refund_payment_id: uuid.UUID | None = None


# --- Deciding (one function, every path) --------------------------------------------------


def _status(value: str) -> PaymentStatus:
    try:
        return PaymentStatus(value)
    except ValueError:
        return PaymentStatus.CREATED  # e.g. "pending" (cash on delivery): not money yet


def _merge_status(current: PaymentStatus, new: PaymentStatus) -> PaymentStatus:
    """Webhooks arrive in any order: once captured (or refunded) a payment never goes back
    to authorized or failed."""
    if current == PaymentStatus.REFUNDED:
        return current
    if current == PaymentStatus.CAPTURED and new != PaymentStatus.REFUNDED:
        return current
    return new


def _mismatch(order: settlement.Order, p: RazorpayPayment) -> str | None:
    if p.currency != order.currency:
        return f"currency {p.currency} instead of {order.currency}"
    if p.amount != order.total_paise:
        return f"amount {p.amount} paise instead of the order total {order.total_paise}"
    return None


def paid_order(order: settlement.Order) -> tickets.PaidOrder:
    """What the tickets module needs to know about a paid order."""
    return tickets.PaidOrder(
        order_id=order.id,
        event_id=order.event_id,
        user_id=order.user_id,
        subtotal_paise=order.subtotal_paise,
        discount_paise=order.discount_paise,
        total_paise=order.total_paise,
        promo_code=order.promo_code,
        items=tuple(
            tickets.PaidItem(
                order_item_id=item.id,
                tier_id=item.tier_id,
                tier_name=item.tier_name,
                quantity=item.quantity,
                unit_price_paise=item.unit_price_paise,
            )
            for item in order.items
        ),
    )


async def _queue_refund_notice(
    db: AsyncSession, order: settlement.Order, payment: Payment, reason: str
) -> None:
    """The refund email (D-051), queued with the refund decision."""
    brief = (await inventory.event_briefs(db, {order.event_id})).get(order.event_id)
    await notify.queue(
        db,
        notify.NotificationKind.REFUND_NOTICE,
        user_id=order.user_id,
        ref_id=payment.id,
        payload={
            "event_title": brief.title if brief else "your event",
            "amount_paise": payment.amount_paise,
            "order_ref": str(order.id).split("-")[-1][-8:].upper(),
            "reason": reason,
        },
    )


async def apply_payment(db: AsyncSession, p: RazorpayPayment, *, now: datetime) -> Applied:
    """Record a Razorpay payment and, if it is captured and correct, settle its order.
    Runs in the caller's transaction; the caller commits (and then queues any refund).
    Idempotent: the same payment applied again changes nothing."""
    if not p.order_id:
        return Applied(Outcome.IGNORED)
    found = await settlement.find_by_razorpay_order(db, p.order_id)
    if found is None:
        logger.info("payment %s is for an unknown Razorpay order; ignored", p.id)
        return Applied(Outcome.IGNORED)

    # Event share lock, then the order row: every confirmer of this order queues here.
    locked = await settlement.lock_for_settlement(db, found.id)
    order = locked.order

    row = await db.scalar(
        select(Payment)
        .where(Payment.razorpay_payment_id == p.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    previous = row.status if row is not None else None
    if row is None:
        row = Payment(
            order_id=order.id,
            razorpay_payment_id=p.id,
            razorpay_order_id=p.order_id,
            amount_paise=p.amount,
            currency=p.currency,
            status=_status(p.status),
        )
        db.add(row)
    else:
        row.status = _merge_status(row.status, _status(p.status))
        row.amount_paise = p.amount
        row.currency = p.currency
    row.method = p.method or row.method
    if p.error_code:
        row.error_code = p.error_code[:100]
        row.error_description = (p.error_description or "")[:500] or None
    await db.flush()

    if p.status != PaymentStatus.CAPTURED:
        return Applied(Outcome.RECORDED)
    if previous in (PaymentStatus.CAPTURED, PaymentStatus.REFUNDED):
        return Applied(Outcome.ALREADY)

    problem = _mismatch(order, p)
    if problem is not None:
        row.review_note = problem
        await db.flush()
        logger.error(
            "payment %s for order %s NOT confirmed (%s); needs manual review",
            p.id,
            order.id,
            problem,
        )
        return Applied(Outcome.REVIEW)

    if order.status == OrderStatus.PENDING_PAYMENT:
        await settlement.mark_paid(db, order, now)
        await tickets.issue_for_order(db, paid_order(order))
        logger.info("order %s paid (payment %s)", order.id, p.id)
        return Applied(Outcome.PAID)

    if order.status in (OrderStatus.EXPIRED, OrderStatus.CANCELLED):
        if await settlement.retake_and_mark_paid(db, locked, now):
            await tickets.issue_for_order(db, paid_order(order))
            logger.info("late payment %s: order %s paid, seats taken again", p.id, order.id)
            return Applied(Outcome.PAID)
        await settlement.mark_refund_pending(db, order)
        reason = (
            "seats_gone"
            if locked.event_status == inventory.EventStatus.PUBLISHED
            else "event_cancelled"
        )
        logger.info("late payment %s: %s, refunding order %s", p.id, reason, order.id)
    else:
        # Paid already (or being refunded) by another payment: this one is extra. The
        # order (and its tickets) stay as they are.
        reason = "extra_payment"
        logger.warning(
            "extra payment %s for order %s (%s): refunding", p.id, order.id, order.status
        )

    row.refund_requested_at = now
    await db.flush()
    await _queue_refund_notice(db, order, row, reason)
    return Applied(Outcome.REFUND, refund_payment_id=row.id)


# --- Refund jobs --------------------------------------------------------------------------

_pool: ArqRedis | None = None


async def enqueue_refund(payment_id: uuid.UUID) -> None:
    """Queue the refund job. If Redis is unreachable the reconcile cron queues it later
    (any payment with refund_requested_at and no refunded_at)."""
    global _pool
    try:
        if _pool is None:
            _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await _pool.enqueue_job("refund_payment", str(payment_id), _job_id=f"refund:{payment_id}")
    except Exception:
        logger.exception("couldn't queue the refund of payment %s; the cron will retry", payment_id)


async def _after_commit(db: AsyncSession, applied: Applied | None) -> None:
    await notify.send_soon(db)
    if applied is not None and applied.refund_payment_id is not None:
        await enqueue_refund(applied.refund_payment_id)


async def refund(db: AsyncSession, payment_id: uuid.UUID) -> bool:
    """Give a payment's money back in full through Razorpay, then mark the payment (and a
    refund_pending order) refunded. Safe to run twice: Razorpay's refund idempotency header
    returns the same refund, and a refunded payment is skipped. True if it refunded now."""
    row = await db.get(Payment, payment_id)
    if row is None or row.refunded_at is not None or row.refund_requested_at is None:
        await db.rollback()
        return False
    rzp_payment_id, order_id = row.razorpay_payment_id, row.order_id
    await db.commit()  # no transaction stays open during the network call

    refund_id = await razorpay.refund_in_full(
        rzp_payment_id,
        idempotency_key=f"pravesh-refund-{payment_id}",
        notes={"order_id": str(order_id), "reason": "seats_unavailable_or_extra_payment"},
    )

    # Lock order: the order row, then its payment (as apply_payment does).
    order_changed = await settlement.mark_refunded(db, order_id)
    if order_changed:  # a refunded order's tickets are never valid (D-048)
        await tickets.void_order_tickets(db, order_id, reason=tickets.VoidReason.REFUNDED)
    await db.execute(
        update(Payment)
        .where(Payment.id == payment_id, Payment.refunded_at.is_(None))
        .values(status=PaymentStatus.REFUNDED, refund_id=refund_id, refunded_at=func.now())
    )
    await db.commit()
    logger.info(
        "payment %s refunded (%s); order %s refunded: %s",
        payment_id,
        refund_id,
        order_id,
        order_changed,
    )
    return True


# --- Webhook ------------------------------------------------------------------------------


async def handle_webhook(
    db: AsyncSession, raw: bytes, signature: str | None, event_id: str | None, *, now: datetime
) -> Outcome:
    """Process one Razorpay webhook. The signature is checked on the raw bytes before
    anything is parsed. The event id is inserted in the same transaction as the processing,
    so a redelivery (or a twin sent at the same moment) is processed exactly once."""
    if not razorpay.webhook_signature_ok(raw, signature):
        raise BadRequestError("Invalid webhook signature.")
    if not event_id:
        raise BadRequestError("Missing x-razorpay-event-id.")
    try:
        payload = json.loads(raw)
        event_type = str(payload["event"])
    except ValueError, KeyError, TypeError:
        raise BadRequestError("Unreadable webhook body.") from None

    inserted = await db.scalar(
        insert(WebhookEvent)
        .values(event_id=event_id[:100], event_type=event_type[:60])
        .on_conflict_do_nothing(index_elements=[WebhookEvent.event_id])
        .returning(WebhookEvent.event_id)
    )
    if inserted is None:
        await db.rollback()
        return Outcome.DUPLICATE

    applied: Applied | None = None
    if event_type in PAYMENT_EVENTS:
        try:
            entity = payload["payload"]["payment"]["entity"]
            payment = RazorpayPayment.from_entity(entity)
        except KeyError, TypeError, ValueError:
            await db.rollback()
            raise BadRequestError("Unreadable webhook body.") from None
        applied = await apply_payment(db, payment, now=now)

    await db.execute(
        update(WebhookEvent).where(WebhookEvent.event_id == inserted).values(processed_at=now)
    )
    await db.commit()
    await _after_commit(db, applied)
    return applied.outcome if applied else Outcome.IGNORED


# --- Verify (after Checkout) --------------------------------------------------------------


async def verify(
    db: AsyncSession, user_id: uuid.UUID, body: VerifyIn, *, now: datetime
) -> VerifyOut:
    """The browser says Checkout succeeded. Check the checkout signature against the Razorpay
    order id WE stored, then ask Razorpay for the payment and apply it like a webhook."""
    if not get_settings().razorpay_enabled:
        raise PaymentsNotSetUp
    order = await settlement.find_by_razorpay_order(db, body.razorpay_order_id, user_id=user_id)
    if order is None or order.razorpay_order_id is None:
        raise NotFoundError("Order not found.")
    rzp_order_id, order_id = order.razorpay_order_id, order.id
    if not razorpay.checkout_signature_ok(
        rzp_order_id, body.razorpay_payment_id, body.razorpay_signature
    ):
        logger.warning("checkout signature mismatch for order %s", order_id)
        raise BadRequestError(COULD_NOT_VERIFY)
    await db.commit()  # end the read before calling Razorpay

    payment = await razorpay.fetch_payment(body.razorpay_payment_id)
    if payment.order_id != rzp_order_id:
        raise BadRequestError(COULD_NOT_VERIFY)
    applied = await apply_payment(db, payment, now=now)
    await db.commit()
    await _after_commit(db, applied)

    status = await db.scalar(select(settlement.Order.status).where(settlement.Order.id == order_id))
    await db.commit()
    shown = "processing" if status == OrderStatus.PENDING_PAYMENT else str(status)
    return VerifyOut(order_id=order_id, status=shown)


# --- Reconcile cron -----------------------------------------------------------------------


async def reconcile(db: AsyncSession, *, now: datetime) -> int:
    """Ask Razorpay about holds that have a Razorpay order (D-041), and re-queue refunds
    whose job never ran. Returns how many orders it confirmed."""
    candidates = await settlement.reconcile_candidates(
        db,
        now=now,
        min_age=RECONCILE_MIN_AGE,
        ended_within=RECONCILE_ENDED_WITHIN,
        limit=RECONCILE_BATCH,
    )
    await db.commit()
    confirmed = 0
    for order_id, rzp_order_id in candidates:
        try:
            found = await razorpay.fetch_order_payments(rzp_order_id)
        except UpstreamError:
            logger.warning("reconcile: couldn't fetch payments of order %s", order_id)
            continue
        for payment in found:
            if payment.status not in (PaymentStatus.CAPTURED, PaymentStatus.FAILED):
                continue
            applied = await apply_payment(db, payment, now=now)
            await db.commit()
            await _after_commit(db, applied)
            if applied.outcome == Outcome.PAID:
                confirmed += 1

    stuck = list(
        (
            await db.scalars(
                select(Payment.id).where(
                    Payment.refund_requested_at.is_not(None),
                    Payment.refund_requested_at <= now - RECONCILE_MIN_AGE,
                    Payment.refunded_at.is_(None),
                )
            )
        ).all()
    )
    await db.commit()
    for payment_id in stuck:
        await enqueue_refund(payment_id)
    if confirmed:
        logger.info("reconcile confirmed %d orders", confirmed)
    return confirmed


# --- Pay (D-043) --------------------------------------------------------------------------


async def start_payment(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    name: str,
    email: str,
    order_id: uuid.UUID,
    now: datetime,
) -> PayOut:
    """Give the browser what Razorpay Checkout needs for this hold, creating the Razorpay
    order the first time. The order row stays locked during that one call, so two clicks
    can't create two Razorpay orders; no seats are locked (the network call is never inside
    a seat-reservation transaction)."""
    settings = get_settings()
    if not settings.razorpay_enabled:
        raise PaymentsNotSetUp
    order = await settlement.lock_own_order(db, user_id, order_id)
    try:
        if order.status == OrderStatus.PAID:
            raise ConflictError("This order is already paid.")
        if order.status != OrderStatus.PENDING_PAYMENT:
            raise ConflictError("This hold has ended, so its seats were released. Start again.")
        seconds_left = int((order.hold_expires_at - now).total_seconds())
        if seconds_left <= 0:
            raise ConflictError(
                "Your hold has expired, so its seats were released. Start again to pick seats."
            )
        if seconds_left < MIN_SECONDS_TO_PAY:
            raise ConflictError(
                "There's less than 30 seconds left on this hold, which isn't enough time to "
                "pay. Cancel it and start again."
            )
        if order.razorpay_order_id is None:
            order.razorpay_order_id = await razorpay.create_order(
                amount_paise=order.total_paise,
                receipt=str(order.id),
                notes={"order_id": str(order.id)},
            )
        rzp_order_id = order.razorpay_order_id
        amount, currency, event_id = order.total_paise, order.currency, order.event_id
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    brief = (await inventory.event_briefs(db, {event_id})).get(event_id)
    return PayOut(
        order_id=order_id,
        key_id=settings.razorpay_key_id,
        razorpay_order_id=rzp_order_id,
        amount=amount,
        currency=currency,
        name="Pravesh",
        description=brief.title if brief else "Tickets",
        prefill=Prefill(name=name, email=email),
        timeout=seconds_left,
    )
