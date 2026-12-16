"""Checkout and orders API (Milestone 5). Every endpoint needs a login; the Origin check
middleware applies to the POSTs like everywhere else."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.booking import service
from app.modules.booking.models import Order
from app.modules.booking.schemas import (
    CheckoutIn,
    LineOut,
    OrderEventOut,
    OrderOut,
    QuoteOut,
)
from app.modules.events import inventory
from app.modules.events.timeutil import now_utc
from app.modules.identity import CurrentUser

router = APIRouter(prefix="/api", tags=["checkout"])

Db = Annotated[AsyncSession, Depends(get_session)]


def _quote_out(q: service.Quote) -> QuoteOut:
    return QuoteOut(
        items=[
            LineOut(
                tier_id=line.tier_id,
                tier_name=line.tier_name,
                quantity=line.quantity,
                unit_price_paise=line.unit_price_paise,
                line_total_paise=line.total,
            )
            for line in q.lines
        ],
        ticket_count=q.ticket_count,
        subtotal_paise=q.subtotal_paise,
        discount_paise=q.discount_paise,
        total_paise=q.total_paise,
        promo_code=q.promo_code,
    )


async def _orders_out(db: AsyncSession, orders: list[Order]) -> list[OrderOut]:
    briefs = await inventory.event_briefs(db, {o.event_id for o in orders})
    now = now_utc()
    out = []
    for order in orders:
        brief = briefs.get(order.event_id)
        out.append(
            OrderOut(
                id=order.id,
                status=order.status,
                hold_expires_at=order.hold_expires_at,
                server_now=now,
                created_at=order.created_at,
                paid_at=order.paid_at,
                cancelled_at=order.cancelled_at,
                items=[
                    LineOut(
                        tier_id=i.tier_id,
                        tier_name=i.tier_name,
                        quantity=i.quantity,
                        unit_price_paise=i.unit_price_paise,
                        line_total_paise=i.quantity * i.unit_price_paise,
                    )
                    for i in order.items
                ],
                ticket_count=order.ticket_count,
                subtotal_paise=order.subtotal_paise,
                discount_paise=order.discount_paise,
                total_paise=order.total_paise,
                promo_code=order.promo_code,
                currency=order.currency,
                event=OrderEventOut(
                    slug=brief.slug,
                    title=brief.title,
                    starts_at=brief.starts_at,
                    timezone=brief.timezone,
                    venue_name=brief.venue_name,
                    city=brief.city,
                )
                if brief
                else None,
            )
        )
    return out


async def _order_out(db: AsyncSession, order: Order) -> OrderOut:
    return (await _orders_out(db, [order]))[0]


@router.post("/checkout/quote")
async def quote(body: CheckoutIn, user: CurrentUser, db: Db) -> QuoteOut:
    """The price of a selection (with a promo code, if given), without reserving seats."""
    return _quote_out(await service.quote(db, user.id, body, now=now_utc()))


@router.post("/checkout/holds", status_code=status.HTTP_201_CREATED)
async def create_hold(
    body: CheckoutIn,
    user: CurrentUser,
    db: Db,
    response: Response,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key", max_length=100)],
) -> OrderOut:
    """Reserve seats for HOLD_MINUTES. Repeating a request with the same Idempotency-Key
    returns the same order (200); the same key with a different request is 409."""
    order, created = await service.create_hold_result(
        db, user.id, body, idempotency_key=idempotency_key, now=now_utc()
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return await _order_out(db, order)


@router.get("/orders/{order_id}")
async def get_order(order_id: uuid.UUID, user: CurrentUser, db: Db) -> OrderOut:
    return await _order_out(db, await service.get_order(db, user.id, order_id, now=now_utc()))


@router.post("/orders/{order_id}/cancel")
async def cancel_order(order_id: uuid.UUID, user: CurrentUser, db: Db) -> OrderOut:
    """Release a pending hold's seats. Safe to repeat."""
    return await _order_out(db, await service.cancel_order(db, user.id, order_id, now=now_utc()))


@router.get("/me/orders")
async def my_orders(user: CurrentUser, db: Db) -> list[OrderOut]:
    return await _orders_out(db, await service.list_orders(db, user.id, now=now_utc()))
