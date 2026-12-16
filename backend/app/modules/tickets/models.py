"""Tickets (D-048): one row per seat of a paid order."""

import uuid
from datetime import datetime
from enum import StrEnum

from sqlalchemy import (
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
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class TicketStatus(StrEnum):
    VALID = "valid"
    USED = "used"  # checked in (Milestone 8)
    VOID = "void"  # refunded, or the event was cancelled; never valid again


class VoidReason(StrEnum):
    REFUNDED = "refunded"
    EVENT_CANCELLED = "event_cancelled"
    ORGANISER_REFUND = "organiser_refund"  # D-061


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (
        # One ticket per seat: confirming an order again never adds tickets (D-048).
        UniqueConstraint("order_item_id", "seat_number"),
        CheckConstraint("seat_number >= 1", name="seat_number_positive"),
        CheckConstraint("code ~ '^[0-9A-HJKMNP-TV-Z]{8}$'", name="code_crockford"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()")
    )
    # Cross-module references by id only (D-003). RESTRICT: a ticket keeps its history.
    order_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("orders.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    order_item_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("order_items.id", ondelete="RESTRICT"), nullable=False
    )
    seat_number: Mapped[int] = mapped_column(Integer, nullable=False)  # 1..quantity in the item
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # SET NULL like order_items: the tier name snapshot below stays.
    tier_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ticket_tiers.id", ondelete="SET NULL")
    )
    tier_name: Mapped[str] = mapped_column(String(60), nullable=False)  # snapshot
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    # 8 Crockford base32 characters, stored without the dash (shown as XXXX-XXXX).
    code: Mapped[str] = mapped_column(String(8), unique=True, nullable=False)
    status: Mapped[TicketStatus] = mapped_column(
        Enum(
            TicketStatus,
            name="ticket_status",
            native_enum=False,
            create_constraint=True,
            length=10,
            values_callable=lambda members: [m.value for m in members],
        ),
        nullable=False,
        server_default=TicketStatus.VALID.value,
    )
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    checked_in_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    checked_in_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class ScanResult(StrEnum):
    VALID = "valid"  # checked in now
    ALREADY_USED = "already_used"
    VOID = "void"
    WRONG_EVENT = "wrong_event"
    INVALID = "invalid"  # not a genuine ticket, or no such code
    UNDONE = "undone"  # the organiser put a checked-in ticket back to valid (log only)


class TicketCheckin(Base):
    """Every scan at the door and every undo (D-055): who, when and with what result. The
    ticket row holds the current state; this is the history (and the scanner's "last scans")."""

    __tablename__ = "ticket_checkins"
    __table_args__ = (Index("ix_ticket_checkins_event_recent", "event_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()")
    )
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    # Empty for scans that matched no ticket of this event (invalid, wrong event).
    ticket_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("tickets.id", ondelete="SET NULL"), index=True
    )
    scanned_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    result: Mapped[ScanResult] = mapped_column(
        Enum(
            ScanResult,
            name="scan_result",
            native_enum=False,
            create_constraint=True,
            length=20,
            values_callable=lambda members: [m.value for m in members],
        ),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
