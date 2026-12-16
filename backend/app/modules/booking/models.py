"""Orders and order items (D-036). A pending_payment order is the seat hold."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class OrderStatus(StrEnum):
    PENDING_PAYMENT = "pending_payment"  # the hold is active
    PAID = "paid"
    EXPIRED = "expired"  # the hold ran out; seats released
    CANCELLED = "cancelled"  # released by the buyer or because the event was cancelled
    # Being refunded: paid after the hold ended and the seats couldn't be taken again
    # (D-044), refunded by the organiser (D-061) or its event was cancelled (D-062). The
    # refund job gives the money back, then the order is refunded.
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"


MAX_TICKETS_PER_ORDER = 4  # D-016


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        # One active hold per buyer per event (D-016), enforced by the database.
        Index(
            "uq_orders_one_active_hold",
            "user_id",
            "event_id",
            unique=True,
            postgresql_where=text("status = 'pending_payment'"),
        ),
        # Same key from the same buyer = the same order (D-036).
        UniqueConstraint("user_id", "idempotency_key"),
        # The cron job looks for expired holds.
        Index(
            "ix_orders_pending_expiry",
            "hold_expires_at",
            postgresql_where=text("status = 'pending_payment'"),
        ),
        # Webhooks and the reconcile cron find our order by Razorpay's order id.
        Index(
            "uq_orders_razorpay_order_id",
            "razorpay_order_id",
            unique=True,
            postgresql_where=text("razorpay_order_id IS NOT NULL"),
        ),
        CheckConstraint("subtotal_paise >= 0", name="subtotal_non_negative"),
        CheckConstraint("discount_paise >= 0", name="discount_non_negative"),
        CheckConstraint("total_paise = subtotal_paise - discount_paise", name="total_adds_up"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()")
    )
    # Cross-module references by id only (D-003).
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    status: Mapped[OrderStatus] = mapped_column(
        Enum(
            OrderStatus,
            name="order_status",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda members: [m.value for m in members],
        ),
        nullable=False,
    )
    hold_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    subtotal_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    discount_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    total_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    promo_code_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("promo_codes.id", ondelete="SET NULL")
    )
    promo_code: Mapped[str | None] = mapped_column(String(20))  # snapshot for display
    # Whether this order holds one counted use of its promo code right now (D-061): taken
    # with the hold, given back on release or refund. A late payment honoured while the code
    # was fully used never counted one (D-046), so its refund gives nothing back.
    promo_use_counted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default=text("false")
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, server_default="INR")
    idempotency_key: Mapped[str] = mapped_column(String(100), nullable=False)
    # SHA-256 of the request, to tell "same retry" from "different request, same key".
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    razorpay_order_id: Mapped[str | None] = mapped_column(String(64))  # set by payments
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # An organiser's (or admin's) refund, or the event's cancellation (D-061, D-062).
    refund_reason: Mapped[str | None] = mapped_column(String(200))
    refund_requested_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    refund_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    items: Mapped[list[OrderItem]] = relationship(
        back_populates="order",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="OrderItem.position",
    )

    @property
    def ticket_count(self) -> int:
        return sum(i.quantity for i in self.items)


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint(f"quantity BETWEEN 1 AND {MAX_TICKETS_PER_ORDER}", name="quantity_range"),
        CheckConstraint("unit_price_paise >= 100", name="unit_price_min"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()")
    )
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # SET NULL: a tier with no live holds may be deleted (D-038); the snapshot remains.
    tier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ticket_tiers.id", ondelete="SET NULL"), index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price_paise: Mapped[int] = mapped_column(Integer, nullable=False)  # snapshot
    tier_name: Mapped[str] = mapped_column(String(60), nullable=False)  # snapshot
    position: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")

    order: Mapped[Order] = relationship(back_populates="items")
