"""ARQ background worker. Run with: uv run arq app.worker.WorkerSettings"""

import logging
from typing import Any, ClassVar

from arq.connections import RedisSettings

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def noop(ctx: dict[str, Any]) -> str:
    """Example job that does nothing. Enqueue with: await pool.enqueue_job("noop")."""
    logger.info("noop job ran (try %s)", ctx.get("job_try"))
    return "ok"


class WorkerSettings:
    functions: ClassVar[list[Any]] = [noop]
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
