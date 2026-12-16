"""Booking's public functions for the payments module (D-041, D-042, D-044).

Payments never writes orders or tiers itself; it calls these inside its own transaction (the
caller commits). They keep booking's lock order: the event row (share lock), then the order,
then tiers in id order, then promo codes. The same order as holds, releases and event
cancellation, so none of them can deadlock with a payment.
"""

import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import NotFoundError
from app.modules.booking.models import Order, OrderStatus
from app.modules.booking.service import ORDER_NOT_FOUND
from app.modules.events import inventory
from app.modules.events.models import EventStatus

__all__ = [
    "Locked",
    "Order",
    "OrderStatus",
    "find_by_razorpay_order",
    "lock_for_settlement",
    "lock_own_order",
    "mark_paid",
    "mark_refund_pending",
    "mark_refunded",
    "reconcile_candidates",
    "retake_and_mark_paid",
]


@dataclass(frozen=True)
class Locked:
    order: Order
    event_status: EventStatus | None


async def lock_own_order(db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> Order:
    """The buyer's own order, row-locked for the rest of the transaction (others: 404)."""
    order = await db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError(ORDER_NOT_FOUND)
    return order


async def find_by_razorpay_order(
    db: AsyncSession, razorpay_order_id: str, *, user_id: uuid.UUID | None = None
) -> Order | None:
    """Our order for a Razorpay order id (a read; nothing is locked)."""
    stmt = select(Order).where(Order.razorpay_order_id == razorpay_order_id)
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)
    return await db.scalar(stmt.execution_options(populate_existing=True))


async def lock_for_settlement(db: AsyncSession, order_id: uuid.UUID) -> Locked:
    """Share-lock the order's event, then lock the order row, and return the fresh order.
    Every confirmation of the same order queues here, so it is decided exactly once."""
    event_id = await db.scalar(select(Order.event_id).where(Order.id == order_id))
    if event_id is None:
        raise NotFoundError(ORDER_NOT_FOUND)
    event_status = await inventory.lock_for_booking(db, event_id)
    order = await db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    assert order is not None
    return Locked(order, event_status)


def _seats(order: Order) -> Counter[uuid.UUID]:
    seats: Counter[uuid.UUID] = Counter()
    for item in order.items:
        if item.tier_id is not None:
            seats[item.tier_id] += item.quantity
    return seats


async def mark_paid(db: AsyncSession, order: Order, now: datetime) -> None:
    """A locked, still-pending order is paid: its reserved seats become sold (D-042). The
    promo use it took at hold time stays taken."""
    assert order.status == OrderStatus.PENDING_PAYMENT
    await inventory.sell_seats(db, _seats(order))
    order.status = OrderStatus.PAID
    order.paid_at = now
    await db.flush()


async def retake_and_mark_paid(db: AsyncSession, locked: Locked, now: datetime) -> bool:
    """A payment arrived for an order whose hold had ended (expired or cancelled; D-044).
    Take its seats again with the same conditional updates a new hold uses, all or nothing
    (a savepoint). True = the order is now paid; False = nothing changed (seats are gone, a
    tier was deleted, or the event isn't on sale), and the caller refunds."""
    order = locked.order
    assert order.status in (OrderStatus.EXPIRED, OrderStatus.CANCELLED)
    if locked.event_status != EventStatus.PUBLISHED:
        return False
    if any(item.tier_id is None for item in order.items):
        return False
    seats = _seats(order)
    savepoint = await db.begin_nested()
    for tier_id in sorted(seats):
        if await inventory.reserve_seats(db, tier_id, seats[tier_id]) is None:
            await savepoint.rollback()
            return False
    await savepoint.commit()
    if order.promo_code_id is not None:
        # Already paid at the discounted price, so honoured whatever the code's state now.
        await inventory.retake_promo_use(db, order.promo_code_id)
    await inventory.sell_seats(db, seats)
    order.status = OrderStatus.PAID
    order.paid_at = now
    order.cancelled_at = None
    await db.flush()
    return True


async def mark_refund_pending(db: AsyncSession, order: Order) -> None:
    order.status = OrderStatus.REFUND_PENDING
    await db.flush()


async def mark_refunded(db: AsyncSession, order_id: uuid.UUID) -> bool:
    """After the refund went through: refund_pending becomes refunded. A paid order (whose
    extra, second payment was refunded) stays paid. True if the order changed."""
    order = await db.scalar(
        select(Order)
        .where(Order.id == order_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None or order.status != OrderStatus.REFUND_PENDING:
        return False
    order.status = OrderStatus.REFUNDED
    await db.flush()
    return True


async def reconcile_candidates(
    db: AsyncSession, *, now: datetime, min_age: timedelta, ended_within: timedelta, limit: int
) -> list[tuple[uuid.UUID, str]]:
    """Orders whose Razorpay payments the reconcile cron should look at: (order id,
    Razorpay order id). Pending holds older than min_age, plus holds that ended (expired or
    cancelled) in the last `ended_within`, so a payment made just before the end whose
    webhook never came is still found."""
    rows = await db.execute(
        select(Order.id, Order.razorpay_order_id)
        .where(
            Order.razorpay_order_id.is_not(None),
            or_(
                (Order.status == OrderStatus.PENDING_PAYMENT) & (Order.created_at <= now - min_age),
                Order.status.in_([OrderStatus.EXPIRED, OrderStatus.CANCELLED])
                & (Order.hold_expires_at >= now - ended_within),
            ),
        )
        .order_by(Order.created_at)
        .limit(limit)
    )
    return [(order_id, rzp_id) for order_id, rzp_id in rows if rzp_id is not None]
