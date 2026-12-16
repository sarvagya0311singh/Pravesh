"""Queueing ARQ jobs from the API (one shared Redis pool).

If Redis is unreachable the error is logged and swallowed: every job queued this way also has
a cron that finds the work in Postgres, so nothing is lost, only delayed.
"""

import logging

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_pool: ArqRedis | None = None


async def enqueue(function: str, *args: object, job_id: str) -> None:
    global _pool
    try:
        if _pool is None:
            _pool = await create_pool(RedisSettings.from_dsn(get_settings().redis_url))
        await _pool.enqueue_job(function, *args, _job_id=job_id)
    except Exception:
        logger.exception(
            "couldn't queue job %s (%s); its cron will pick the work up", job_id, function
        )
