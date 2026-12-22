"""Background jobs of the tickets module (run by the ARQ worker, app/worker.py)."""

from typing import Any

from app.core.db import SessionLocal
from app.modules.events.timeutil import now_utc
from app.modules.tickets import reminders


async def send_event_reminders(ctx: dict[str, Any]) -> int:
    """Every 10 minutes (Milestone 11): queue reminders for events starting within a day."""
    async with SessionLocal() as db:
        return await reminders.queue_reminders(db, now=now_utc())
