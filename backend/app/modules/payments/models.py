"""Payments and received webhook events (D-042)."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class PaymentStatus(StrEnum):
    """Razorpay's payment states that we keep (their names)."""

    CREATED = "created"
    AUTHORIZED = "authorized"
    CAPTURED = "captured"
    FAILED = "failed"
    REFUNDED = "refunded"
    # Ours, not Razorpay's: the refund failed (refund.failed, D-061). The money is still
    # with us; an organiser or admin can retry. Never set back to captured by a webhook.
    REFUND_FAILED = "refund_failed"


class RefundReason(StrEnum):
    """Why we give a payment's money back (sent to Razorpay in the refund's notes)."""

    SEATS_GONE = "seats_gone"
    EVENT_CANCELLED = "event_cancelled"
    EXTRA_PAYMENT = "extra_payment"
    ORGANISER_REFUND = "organiser_refund"


class Payment(Base):
    """One Razorpay payment attempt. An order can have several (a failed card, then UPI)."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()")
    )
    # By id only (D-003). RESTRICT: money records are never deleted with an order.
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    razorpay_payment_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    razorpay_order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    amount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    status: Mapped[PaymentStatus] = mapped_column(
        Enum(
            PaymentStatus,
            name="payment_status",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda members: [m.value for m in members],
        ),
        nullable=False,
    )
    method: Mapped[str | None] = mapped_column(String(30))
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_description: Mapped[str | None] = mapped_column(String(500))
    # Why a captured payment was NOT accepted (wrong amount or currency): manual review.
    review_note: Mapped[str | None] = mapped_column(String(300))
    # Set when we decide to give the money back; the refund job (or the reconcile cron,
    # if the job was lost) does it. Cleared never: refunded_at says it's done.
    refund_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refund_reason: Mapped[str | None] = mapped_column(String(30))  # a RefundReason
    refund_id: Mapped[str | None] = mapped_column(String(64))
    # Razorpay's refund status: pending | processed | failed (from the API, then webhooks).
    refund_status: Mapped[str | None] = mapped_column(String(20))
    # Each retry after a failure needs a new idempotency key (-r1, -r2, ...): Razorpay won't
    # run a request again whose refund already reached a final state.
    refund_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refund_processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refund_failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class WebhookEvent(Base):
    """A Razorpay webhook we've processed, keyed by its x-razorpay-event-id. Inserted in
    the same transaction as the processing, so a redelivery is recognised and skipped."""

    __tablename__ = "webhook_events"

    event_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    event_type: Mapped[str] = mapped_column(String(60), nullable=False)
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
