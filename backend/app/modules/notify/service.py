"""The email outbox (D-050).

1. A module making a change calls `queue(...)` inside its own transaction: one row per email,
   unique (kind, ref_id), so the same email can't be queued twice.
2. After its commit it calls `send_soon(db)`, which hands the new rows to an ARQ job
   (`deliver`). If Redis is down nothing is lost: the cron finds the row.
3. A cron every 30 seconds (`deliver_due`) sends any pending row whose time has come.

Both paths lock the row with `FOR UPDATE SKIP LOCKED` and keep the lock while sending, and
only a `pending` row is sent: when the job and the cron reach the same email at once, one
sends and the other skips it. Resend also gets an idempotency key made from the row id, so
even a crash between "sent" and "marked sent" doesn't email twice (within 24 hours).
Failures are retried with backoff; after MAX_ATTEMPTS the row is marked failed.
"""

import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import event, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session

from app.core import queue as job_queue
from app.core.config import get_settings
from app.modules.notify import render
from app.modules.notify.models import (
    AUTH_KINDS,
    Notification,
    NotificationKind,
    NotificationStatus,
)
from app.modules.notify.senders import EmailError, EmailSender, OutboxFileSender, ResendSender

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
# Wait after attempt 1, 2, 3 and 4 fails (attempt 5 failing means "failed").
BACKOFF = (
    timedelta(seconds=30),
    timedelta(minutes=2),
    timedelta(minutes=10),
    timedelta(minutes=30),
)
DUE_BATCH = 50

_QUEUED = "notify_queued"  # ids inserted in the current transaction
_COMMITTED = "notify_committed"  # ids whose transaction committed, waiting for send_soon


@event.listens_for(Session, "after_commit")
def _committed(session: Session) -> None:
    queued = session.info.pop(_QUEUED, [])
    if queued:
        session.info.setdefault(_COMMITTED, []).extend(queued)


@event.listens_for(Session, "after_rollback")
def _rolled_back(session: Session) -> None:
    session.info.pop(_QUEUED, None)


def get_sender() -> EmailSender:
    settings = get_settings()
    if settings.resend_api_key:
        return ResendSender(api_key=settings.resend_api_key, sender=settings.email_from)
    return OutboxFileSender(settings.email_outbox_dir)


async def queue(
    db: AsyncSession,
    kind: NotificationKind,
    *,
    user_id: uuid.UUID | None = None,
    to_email: str | None = None,
    ref_id: uuid.UUID,
    payload: dict[str, Any],
) -> uuid.UUID | None:
    """Queue an email in the caller's transaction. None if this (kind, ref_id) was queued
    before. Call `send_soon(db)` after committing.

    The recipient is an account (`user_id`: its current address, and nothing is sent once it
    is deactivated) or, for someone who may have no account yet, a plain `to_email`."""
    if (user_id is None) == (to_email is None):
        raise ValueError("give exactly one of user_id or to_email")
    note_id = await db.scalar(
        insert(Notification)
        .values(kind=kind, user_id=user_id, to_email=to_email, ref_id=ref_id, payload=payload)
        .on_conflict_do_nothing(index_elements=[Notification.kind, Notification.ref_id])
        .returning(Notification.id)
    )
    if note_id is not None:
        db.info.setdefault(_QUEUED, []).append(note_id)
    return note_id


async def enqueue_delivery(notification_id: uuid.UUID) -> None:
    await job_queue.enqueue(
        "deliver_notification", str(notification_id), job_id=f"notify:{notification_id}"
    )


async def send_soon(db: AsyncSession) -> None:
    """After a commit: start sending the emails that transaction queued."""
    for note_id in db.info.pop(_COMMITTED, []):
        await enqueue_delivery(note_id)


async def deliver(db: AsyncSession, notification_id: uuid.UUID, *, now: datetime) -> bool:
    """Send one notification now if it is still pending (the job path). True if sent."""
    row = await db.scalar(
        select(Notification)
        .where(
            Notification.id == notification_id,
            Notification.status == NotificationStatus.PENDING,
        )
        .with_for_update(skip_locked=True)
    )
    if row is None:
        await db.rollback()
        return False
    return await _send(db, row, now)


async def deliver_due(db: AsyncSession, *, now: datetime, limit: int = DUE_BATCH) -> int:
    """Send pending notifications whose time has come (the cron path). Returns how many
    were sent."""
    sent = 0
    for _ in range(limit):
        row = await db.scalar(
            select(Notification)
            .where(
                Notification.status == NotificationStatus.PENDING,
                Notification.next_attempt_at <= now,
            )
            .order_by(Notification.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if row is None:
            await db.rollback()
            break
        if await _send(db, row, now):
            sent += 1
    return sent


async def _send(db: AsyncSession, row: Notification, now: datetime) -> bool:
    """Send a locked pending row and record the outcome; commits (releasing the lock)."""
    # Imported here: identity queues emails through this module, so a top-level import
    # would be circular.
    from app.modules.identity.contacts import contact_for

    row.attempts += 1
    try:
        if row.user_id is not None:
            contact = await contact_for(db, row.user_id)
            if contact is None:
                raise EmailError("the account no longer exists", retryable=False)
            to = render.Contact(email=contact.email, name=contact.name)
        else:
            assert row.to_email is not None  # the has_recipient CHECK
            to = render.Contact(email=row.to_email, name="")
        message = render.build(
            row.kind,
            row.payload or {},
            to,
            idempotency_key=f"notification-{row.id}",
        )
        await get_sender().send(message)
    except Exception as exc:
        error = exc if isinstance(exc, EmailError) else None
        if error is None:
            logger.exception("notification %s couldn't be built or sent", row.id)
        reason = str(error) if error else f"unexpected {type(exc).__name__}"
        row.last_error = reason[:500]
        if (error is not None and not error.retryable) or row.attempts >= MAX_ATTEMPTS:
            row.status = NotificationStatus.FAILED
            _forget_link(row)
            logger.error("notification %s (%s) failed: %s", row.id, row.kind, reason)
        else:
            row.next_attempt_at = now + BACKOFF[row.attempts - 1]
            logger.warning(
                "notification %s attempt %d failed (%s); retrying at %s",
                row.id,
                row.attempts,
                reason,
                row.next_attempt_at.isoformat(),
            )
        await db.commit()
        return False

    row.status = NotificationStatus.SENT
    row.sent_at = now
    row.last_error = None
    _forget_link(row)
    await db.commit()
    return True


def _forget_link(row: Notification) -> None:
    """One-time links aren't kept once the email is out (or never will be)."""
    if row.kind in AUTH_KINDS:
        row.payload = None
