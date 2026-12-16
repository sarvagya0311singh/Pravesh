"""Emails that ended failed, for the admin's "Needs attention" list (D-063). Shows the kind,
when and why, never the email's content or the recipient's address."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.notify.models import Notification, NotificationKind, NotificationStatus


@dataclass(frozen=True)
class FailedEmail:
    id: uuid.UUID
    kind: NotificationKind
    attempts: int
    last_error: str | None
    created_at: datetime


async def failed_emails(db: AsyncSession, *, limit: int = 100) -> list[FailedEmail]:
    rows = await db.execute(
        select(
            Notification.id,
            Notification.kind,
            Notification.attempts,
            Notification.last_error,
            Notification.created_at,
        )
        .where(Notification.status == NotificationStatus.FAILED)
        .order_by(Notification.created_at.desc())
        .limit(limit)
    )
    return [FailedEmail(*row) for row in rows]
