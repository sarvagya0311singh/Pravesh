"""Reminder emails (Milestone 11): in the 24 hours before a published event starts, each
buyer with a valid ticket gets one reminder.

- An ARQ cron runs `queue_reminders` every 10 minutes.
- The ref_id is made from the event, the buyer and the start time, so the outbox's unique
  (kind, ref_id) sends it once however often (or however concurrently) the cron runs, and a
  rescheduled event gets a new reminder.
- Buyers whose valid tickets were all bought within 24 hours of the start are skipped: their
  confirmation email is still fresh.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules import notify
from app.modules.events import inventory
from app.modules.events.timeutil import event_when
from app.modules.tickets.models import Ticket, TicketStatus

WINDOW = timedelta(hours=24)
# Fixed namespace for reminder ref_ids (any constant UUID; never change it).
REMINDER_NAMESPACE = uuid.UUID("0193f0a2-5c1e-7d4b-9a6e-2f8c1b7d3e40")


def reminder_ref(event_id: uuid.UUID, user_id: uuid.UUID, starts_at: datetime) -> uuid.UUID:
    return uuid.uuid5(REMINDER_NAMESPACE, f"{event_id}:{user_id}:{starts_at.isoformat()}")


async def queue_reminders(db: AsyncSession, *, now: datetime, commit: bool = True) -> int:
    """Queue the reminders that are due. Returns how many new ones were queued."""
    events = await inventory.published_starting_between(db, now, now + WINDOW)
    tickets_url = f"{get_settings().frontend_url.rstrip('/')}/tickets"
    queued = 0
    for event in events:
        rows = await db.execute(
            select(Ticket.user_id, func.count())
            .where(Ticket.event_id == event.id, Ticket.status == TicketStatus.VALID)
            .group_by(Ticket.user_id)
            # At least one of their tickets was bought more than a day before the start.
            .having(func.min(Ticket.issued_at) <= event.starts_at - WINDOW)
        )
        for user_id, ticket_count in rows.all():
            note = await notify.queue(
                db,
                notify.NotificationKind.EVENT_REMINDER,
                user_id=user_id,
                ref_id=reminder_ref(event.id, user_id, event.starts_at),
                payload={
                    "event": {
                        "title": event.title,
                        "when": event_when(event.starts_at, event.timezone),
                        "venue_name": event.venue_name,
                        "venue_address": event.venue_address,
                        "city": event.city,
                    },
                    "ticket_count": int(ticket_count),
                    "tickets_url": tickets_url,
                },
            )
            queued += note is not None
    if commit:
        await db.commit()
        await notify.send_soon(db)
    return queued
