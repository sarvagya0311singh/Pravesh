"""Background jobs of the notify module (run by the ARQ worker, app/worker.py)."""

import uuid
from typing import Any

from app.core.db import SessionLocal
from app.modules.events.timeutil import now_utc
from app.modules.notify import service


async def deliver_notification(ctx: dict[str, Any], notification_id: uuid.UUID | str) -> bool:
    """Queued right after the change that created the email commits."""
    async with SessionLocal() as db:
        return await service.deliver(db, uuid.UUID(str(notification_id)), now=now_utc())


async def send_pending_notifications(ctx: dict[str, Any]) -> int:
    """Every 30 seconds: anything pending and due (lost jobs, retries after backoff)."""
    async with SessionLocal() as db:
        return await service.deliver_due(db, now=now_utc())
