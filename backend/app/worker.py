"""ARQ background worker. Run with: uv run arq app.worker.WorkerSettings"""

import logging
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.modules.identity.jobs import cleanup_expired_sessions

logger = logging.getLogger(__name__)


async def noop(ctx: dict[str, Any]) -> str:
    """Example job that does nothing. Enqueue with: await pool.enqueue_job("noop")."""
    logger.info("noop job ran (try %s)", ctx.get("job_try"))
    return "ok"


class WorkerSettings:
    functions: ClassVar[list[Any]] = [noop, cleanup_expired_sessions]
    cron_jobs: ClassVar[list[Any]] = [
        # Daily at 03:00 UTC (08:30 IST), a quiet hour.
        cron(cleanup_expired_sessions, hour={3}, minute={0}, run_at_startup=False),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
