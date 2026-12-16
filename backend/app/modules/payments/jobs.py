"""Background jobs of the payments module (run by the ARQ worker, app/worker.py)."""

import logging
import uuid
from typing import Any

from app.core.db import SessionLocal
from app.modules.events.timeutil import now_utc
from app.modules.payments import service

logger = logging.getLogger(__name__)


async def reconcile_payments(ctx: dict[str, Any]) -> int:
    """Every 2 minutes (D-041): confirm payments whose webhook never came, and re-queue
    refunds whose job was lost."""
    async with SessionLocal() as db:
        return await service.reconcile(db, now=now_utc())


async def refund_payment(ctx: dict[str, Any], payment_id: uuid.UUID | str) -> bool:
    """Refund one payment in full (D-044). Queued after a late payment found no seats, or
    for an extra payment on an already-paid order."""
    async with SessionLocal() as db:
        return await service.refund(db, uuid.UUID(str(payment_id)))
