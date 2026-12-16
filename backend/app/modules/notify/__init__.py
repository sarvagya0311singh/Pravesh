"""Notify module: the email outbox (Milestone 7, D-050).

Other modules queue emails in their own transaction and start sending after commit:

    from app.modules import notify
    await notify.queue(
        db, notify.NotificationKind.TICKET_CONFIRMATION, user_id=..., ref_id=..., payload={...}
    )
    await db.commit()
    await notify.send_soon(db)
"""

from app.modules.notify.models import NotificationKind
from app.modules.notify.service import queue, send_soon

__all__ = ["NotificationKind", "queue", "send_soon"]
