"""The email outbox (D-050): one row per email, written in the same transaction as the change
it reports, then sent by the worker."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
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
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base


class NotificationKind(StrEnum):
    TICKET_CONFIRMATION = "ticket_confirmation"  # ref_id = order id
    REFUND_NOTICE = "refund_notice"  # ref_id = payment id (one email per refunded payment)
    VERIFY_EMAIL = "verify_email"  # ref_id = auth token id
    PASSWORD_RESET = "password_reset"  # ref_id = auth token id


# Their payload holds a one-time link: it is wiped once the email is sent (or gives up).
AUTH_KINDS = frozenset({NotificationKind.VERIFY_EMAIL, NotificationKind.PASSWORD_RESET})


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"  # gave up after MAX_ATTEMPTS (or a permanent error)


def _enum(cls: type[StrEnum], name: str, length: int) -> Enum:
    return Enum(
        cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        length=length,
        values_callable=lambda members: [m.value for m in members],
    )


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        # The same email is never queued twice (D-050).
        UniqueConstraint("kind", "ref_id"),
        # The cron picks due rows.
        Index(
            "ix_notifications_due",
            "next_attempt_at",
            postgresql_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("uuidv7()")
    )
    kind: Mapped[NotificationKind] = mapped_column(
        _enum(NotificationKind, "notification_kind", 30), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ref_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    # What the template needs, captured by the module that made the change (builder choice,
    # D-052). Rendering later never reaches into other modules' tables.
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[NotificationStatus] = mapped_column(
        _enum(NotificationStatus, "notification_status", 10),
        nullable=False,
        server_default=NotificationStatus.PENDING.value,
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    last_error: Mapped[str | None] = mapped_column(String(500))
    next_attempt_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
