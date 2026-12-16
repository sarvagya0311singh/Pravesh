"""Payments' public read functions for the dashboard and admin (Milestone 9, D-059, D-063).
Money is summed in SQL. Orders are matched to events through booking's `event_orders`
subquery, so payments never reads booking's table itself."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.booking import settlement
from app.modules.payments.models import Payment, PaymentStatus

# Money that reached us and was accepted: captured, including what was refunded since.
# Payments held for review (wrong amount or currency) are not an organiser's revenue.
_RECEIVED = (PaymentStatus.CAPTURED, PaymentStatus.REFUNDED, PaymentStatus.REFUND_FAILED)


@dataclass(frozen=True)
class Money:
    gross_paise: int
    refunded_paise: int  # Razorpay accepted the refund
    refunding_paise: int  # decided, not accepted yet (including failed ones to retry)

    @property
    def net_paise(self) -> int:
        return self.gross_paise - self.refunded_paise - self.refunding_paise


async def money_for_events(db: AsyncSession, event_ids: set[uuid.UUID]) -> dict[uuid.UUID, Money]:
    """Gross, refunded and refunding money per event, one grouped query."""
    if not event_ids:
        return {}
    eo = settlement.event_orders().subquery("eo")
    received = Payment.status.in_(_RECEIVED) & Payment.review_note.is_(None)
    rows = await db.execute(
        select(
            eo.c.event_id,
            func.coalesce(func.sum(case((received, Payment.amount_paise), else_=0)), 0),
            func.coalesce(
                func.sum(
                    case((Payment.status == PaymentStatus.REFUNDED, Payment.amount_paise), else_=0)
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (
                            received
                            & Payment.refund_requested_at.is_not(None)
                            & (Payment.status != PaymentStatus.REFUNDED),
                            Payment.amount_paise,
                        ),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .join(eo, eo.c.order_id == Payment.order_id)
        .where(eo.c.event_id.in_(event_ids))
        .group_by(eo.c.event_id)
    )
    return {
        event_id: Money(int(gross), int(refunded), int(refunding))
        for event_id, gross, refunded, refunding in rows
    }


async def failed_refund_orders(db: AsyncSession, order_ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """Which of these orders have a refund that failed (for badges)."""
    if not order_ids:
        return set()
    rows = await db.scalars(
        select(Payment.order_id).where(
            Payment.order_id.in_(order_ids), Payment.status == PaymentStatus.REFUND_FAILED
        )
    )
    return set(rows.all())


@dataclass(frozen=True)
class FailedRefund:
    payment_id: uuid.UUID
    order_id: uuid.UUID
    event_id: uuid.UUID
    amount_paise: int
    failed_at: datetime | None
    attempts: int


async def failed_refunds(
    db: AsyncSession, *, event_id: uuid.UUID | None = None, limit: int = 100
) -> list[FailedRefund]:
    """Refunds Razorpay reported as failed, newest first: one event's, or all (admin)."""
    eo = settlement.event_orders().subquery("eo")
    stmt = (
        select(
            Payment.id,
            Payment.order_id,
            eo.c.event_id,
            Payment.amount_paise,
            Payment.refund_failed_at,
            Payment.refund_attempts,
        )
        .join(eo, eo.c.order_id == Payment.order_id)
        .where(Payment.status == PaymentStatus.REFUND_FAILED)
        .order_by(Payment.refund_failed_at.desc().nulls_last(), Payment.id)
        .limit(limit)
    )
    if event_id is not None:
        stmt = stmt.where(eo.c.event_id == event_id)
    return [FailedRefund(*row) for row in await db.execute(stmt)]


@dataclass(frozen=True)
class PaymentReview:
    payment_id: uuid.UUID
    order_id: uuid.UUID
    event_id: uuid.UUID
    razorpay_payment_id: str
    amount_paise: int
    currency: str
    review_note: str
    created_at: datetime


async def payments_needing_review(db: AsyncSession, *, limit: int = 100) -> list[PaymentReview]:
    """Captured payments that were not accepted (amount or currency mismatch, D-041)."""
    eo = settlement.event_orders().subquery("eo")
    rows = await db.execute(
        select(
            Payment.id,
            Payment.order_id,
            eo.c.event_id,
            Payment.razorpay_payment_id,
            Payment.amount_paise,
            Payment.currency,
            Payment.review_note,
            Payment.created_at,
        )
        .join(eo, eo.c.order_id == Payment.order_id)
        .where(Payment.review_note.is_not(None))
        .order_by(Payment.created_at.desc())
        .limit(limit)
    )
    return [PaymentReview(*row) for row in rows]
