"""Background jobs of the identity module (run by the ARQ worker)."""

import logging
from typing import Any

from app.core.db import SessionLocal
from app.modules.identity import service

logger = logging.getLogger(__name__)


async def cleanup_expired_sessions(ctx: dict[str, Any]) -> int:
    """Delete expired sessions (daily cron). Expired sessions are already rejected at login
    time; this only keeps the table small."""
    async with SessionLocal() as db:
        deleted = await service.delete_expired_sessions(db)
    logger.info("deleted %s expired sessions", deleted)
    return deleted
