"""Events, ticket tiers and promo codes (D-026, D-027). Money is integer paise (D-019)."""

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
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Category(StrEnum):
    CONCERT = "concert"
    COMEDY = "comedy"
    THEATRE = "theatre"
    WORKSHOP = "workshop"
    SPORTS = "sports"
    FESTIVAL = "festival"
    CONFERENCE = "conference"
    OTHER = "other"


class EventStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    CANCELLED = "cancelled"


class PromoKind(StrEnum):
    PERCENT = "percent"
    FLAT = "flat"


def _str_enum(enum: type[StrEnum], name: str) -> Enum:
    # varchar + CHECK, like users.role (D-025)
    return Enum(
        enum,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [m.value for m in members],
    )


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()"))


def _created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _updated_at() -> Mapped[datetime]:
    return mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
        CheckConstraint("capacity BETWEEN 1 AND 100000", name="capacity_range"),
        # The public listing: published events in start order (D-031).
        Index("ix_events_status_starts_at", "status", "starts_at"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Cross-module reference by id only (D-003): the events module never queries users.
    organiser_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    slug: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    category: Mapped[Category] = mapped_column(
        _str_enum(Category, "event_category"), nullable=False
    )
    venue_name: Mapped[str] = mapped_column(String(120), nullable=False, server_default="")
    venue_address: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    city: Mapped[str] = mapped_column(String(80), nullable=False, server_default="")
    timezone: Mapped[str] = mapped_column(String(64), nullable=False, server_default="Asia/Kolkata")
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    cover_image_key: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[EventStatus] = mapped_column(
        _str_enum(EventStatus, "event_status"),
        nullable=False,
        server_default=EventStatus.DRAFT.value,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    tiers: Mapped[list[TicketTier]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TicketTier.sort_order",
    )
    promo_codes: Mapped[list[PromoCode]] = relationship(
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="PromoCode.created_at",
    )


class TicketTier(Base):
    __tablename__ = "ticket_tiers"
    __table_args__ = (
        CheckConstraint("price_paise >= 100", name="price_min_one_rupee"),
        CheckConstraint("quantity >= 1", name="quantity_positive"),
        CheckConstraint(
            "sale_starts_at IS NULL OR sale_ends_at IS NULL OR sale_starts_at < sale_ends_at",
            name="sale_window_order",
        ),
        # Inventory (D-035): the database itself refuses to oversell.
        CheckConstraint("reserved_count >= 0", name="reserved_non_negative"),
        CheckConstraint("reserved_count <= quantity", name="reserved_within_quantity"),
        CheckConstraint("sold_count >= 0", name="sold_non_negative"),
        CheckConstraint("sold_count <= reserved_count", name="sold_within_reserved"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(60), nullable=False)
    description: Mapped[str] = mapped_column(String(300), nullable=False, server_default="")
    price_paise: Mapped[int] = mapped_column(Integer, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    sale_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sale_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    # Seats in active holds plus sold seats, and sold seats (D-035). Changed only through
    # the conditional updates in events.inventory, never read-modify-write.
    reserved_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    sold_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    event: Mapped[Event] = relationship(back_populates="tiers")


class PromoCode(Base):
    __tablename__ = "promo_codes"
    __table_args__ = (
        UniqueConstraint("event_id", "code"),
        CheckConstraint("code ~ '^[A-Z0-9-]{3,20}$'", name="code_format"),
        CheckConstraint(
            "(kind = 'percent' AND value BETWEEN 1 AND 100) OR (kind = 'flat' AND value >= 100)",
            name="value_range",
        ),
        CheckConstraint("max_uses IS NULL OR max_uses >= 1", name="max_uses_positive"),
        CheckConstraint(
            "valid_from IS NULL OR valid_until IS NULL OR valid_from < valid_until",
            name="valid_window_order",
        ),
        # Uses held by pending or paid orders (D-037).
        CheckConstraint("used_count >= 0", name="used_non_negative"),
        CheckConstraint("max_uses IS NULL OR used_count <= max_uses", name="used_within_max"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    # Indexed by the leading column of the (event_id, code) unique constraint.
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    code: Mapped[str] = mapped_column(String(20), nullable=False)
    kind: Mapped[PromoKind] = mapped_column(_str_enum(PromoKind, "promo_kind"), nullable=False)
    # Percent (1-100) or flat amount in paise (>= 100).
    value: Mapped[int] = mapped_column(Integer, nullable=False)
    max_uses: Mapped[int | None] = mapped_column(Integer)
    valid_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    event: Mapped[Event] = relationship(back_populates="promo_codes")


class EventStaff(Base):
    """Check-in staff of one event (D-054): they may scan its tickets, nothing else."""

    __tablename__ = "event_staff"
    __table_args__ = (UniqueConstraint("event_id", "user_id"),)

    id: Mapped[uuid.UUID] = _uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False
    )
    # Cross-module references by id only (D-003).
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    added_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = _created_at()


class StaffInvite(Base):
    """An emailed invite to join an event's check-in staff (D-054). Only the SHA-256 hash of
    the link's token is stored; the link works once, for 7 days."""

    __tablename__ = "staff_invites"

    id: Mapped[uuid.UUID] = _uuid_pk()
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)  # lower case
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = _created_at()
