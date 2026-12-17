"""Background jobs of the booking module (run by the ARQ worker, app/worker.py)."""

import logging
from typing import Any

from app.core.db import SessionLocal
from app.modules.booking import gate, service
from app.modules.events.timeutil import now_utc

logger = logging.getLogger(__name__)


async def release_expired_holds(ctx: dict[str, Any]) -> int:
    """Every 30 seconds (D-035): expire holds whose time is up and give their seats and
    promo uses back. Works in batches of 500 until none are left."""
    total = 0
    async with SessionLocal() as db:
        while True:
            released = await service.release_expired(db, now=now_utc())
            total += released
            if released < 500:
                break
    if total:
        logger.info("released %d expired holds", total)
    return total


async def resync_gate(ctx: dict[str, Any]) -> int:
    """Every 30 seconds (D-067): set the fast gate's Redis counters from Postgres, which
    removes any drift."""
    async with SessionLocal() as db:
        return await gate.resync(db, now=now_utc())
