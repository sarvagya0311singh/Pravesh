"""Booking's public read functions for the organiser dashboard and CSV exports (Milestone 9,
D-059, D-060). Counts and sums are SQL aggregates; lists are read in pages or batches."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.booking.models import Order, OrderItem, OrderStatus

# Orders that are real sales to an organiser: paid, or paid and then refunded.
EVER_PAID = (OrderStatus.PAID, OrderStatus.REFUND_PENDING, OrderStatus.REFUNDED)


@dataclass(frozen=True)
class StatusCount:
    status: OrderStatus
    orders: int
    tickets: int


async def order_status_counts(db: AsyncSession, event_id: uuid.UUID) -> list[StatusCount]:
    """Orders and their tickets per status (holds and expired holds included)."""
    rows = await db.execute(
        select(
            Order.status,
            func.count(func.distinct(Order.id)),
            func.coalesce(func.sum(OrderItem.quantity), 0),
        )
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.event_id == event_id)
        .group_by(Order.status)
        .order_by(Order.status)
    )
    return [StatusCount(status, orders, int(tickets)) for status, orders, tickets in rows]


async def sales_by_day(db: AsyncSession, event_id: uuid.UUID, tz: str) -> list[tuple[date, int]]:
    """Tickets in paid orders per day of payment, in the event's time zone (D-059). Days
    without sales are absent; the caller fills them in."""
    day = cast(func.timezone(tz, Order.paid_at), Date)
    rows = await db.execute(
        select(day, func.sum(OrderItem.quantity))
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(
            Order.event_id == event_id,
            Order.status == OrderStatus.PAID,
            Order.paid_at.is_not(None),
        )
        .group_by(day)
        .order_by(day)
    )
    return [(d, int(n)) for d, n in rows]


@dataclass(frozen=True)
class OrderRow:
    id: uuid.UUID
    user_id: uuid.UUID
    status: OrderStatus
    tickets: int
    tiers: str  # "Front row × 2, Balcony × 1"  # noqa: RUF003
    subtotal_paise: int
    discount_paise: int
    total_paise: int
    promo_code: str | None
    paid_at: datetime | None
    refund_reason: str | None
    created_at: datetime


def _row(order: Order) -> OrderRow:
    return OrderRow(
        id=order.id,
        user_id=order.user_id,
        status=order.status,
        tickets=order.ticket_count,
        tiers=", ".join(f"{i.tier_name} × {i.quantity}" for i in order.items),  # noqa: RUF001
        subtotal_paise=order.subtotal_paise,
        discount_paise=order.discount_paise,
        total_paise=order.total_paise,
        promo_code=order.promo_code,
        paid_at=order.paid_at,
        refund_reason=order.refund_reason,
        created_at=order.created_at,
    )


async def recent_orders(
    db: AsyncSession, event_id: uuid.UUID, *, limit: int = 10
) -> list[OrderRow]:
    """The newest sales (paid, being refunded or refunded), newest first."""
    orders = await db.scalars(
        select(Order)
        .where(Order.event_id == event_id, Order.status.in_(EVER_PAID))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .limit(limit)
    )
    return [_row(o) for o in orders]


async def order_batch(
    db: AsyncSession, event_id: uuid.UUID, *, after: uuid.UUID | None, limit: int
) -> list[OrderRow]:
    """One batch of an event's sales in id order, after `after` (keyset paging): the orders
    CSV reads them like this, so a large event is never loaded at once."""
    stmt = (
        select(Order)
        .where(Order.event_id == event_id, Order.status.in_(EVER_PAID))
        .order_by(Order.id)
        .limit(limit)
    )
    if after is not None:
        stmt = stmt.where(Order.id > after)
    return [_row(o) for o in await db.scalars(stmt)]


async def paid_at_for(db: AsyncSession, order_ids: set[uuid.UUID]) -> dict[uuid.UUID, datetime]:
    if not order_ids:
        return {}
    rows = await db.execute(
        select(Order.id, Order.paid_at).where(Order.id.in_(order_ids), Order.paid_at.is_not(None))
    )
    return {order_id: paid_at for order_id, paid_at in rows if paid_at is not None}


async def order_buyers(db: AsyncSession, order_ids: set[uuid.UUID]) -> dict[uuid.UUID, uuid.UUID]:
    """The buyer (user id) of each order."""
    if not order_ids:
        return {}
    rows = await db.execute(select(Order.id, Order.user_id).where(Order.id.in_(order_ids)))
    return {order_id: user_id for order_id, user_id in rows}


async def orders_by_id(db: AsyncSession, order_ids: set[uuid.UUID]) -> dict[uuid.UUID, OrderRow]:
    """The orders behind a page of attendee rows (status, total, tickets for the refund step)."""
    if not order_ids:
        return {}
    orders = await db.scalars(select(Order).where(Order.id.in_(order_ids)))
    return {o.id: _row(o) for o in orders}
