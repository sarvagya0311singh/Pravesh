"""Fixed-window rate limiting on Redis (D-022).

A window starts with the first counted hit and lasts `window_seconds`; the counter then expires.
Keys are namespaced under `rl:`.

If Redis can't be reached, limits fail OPEN (D-085): the request goes ahead and a warning is
logged. Redis briefly down must not stop people logging in or checking tickets in; argon2's
cost still slows password guessing, and the limits come back as soon as Redis does.
"""

import logging

from redis.exceptions import RedisError

from app.core.redis import redis_client

logger = logging.getLogger(__name__)

PREFIX = "rl:"


async def hits(key: str) -> int:
    """How many hits are counted for `key` in the current window."""
    try:
        value = await redis_client.get(PREFIX + key)
    except RedisError, OSError:
        logger.warning("rate limit %s not checked: Redis is unreachable", key)
        return 0
    return int(value) if value else 0


async def hit(key: str, window_seconds: int) -> int:
    """Count one hit and return the new total. The window starts at the first hit."""
    try:
        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.incr(PREFIX + key)
            pipe.expire(PREFIX + key, window_seconds, nx=True)
            total, _ = await pipe.execute()
    except RedisError, OSError:
        logger.warning("rate limit %s not counted: Redis is unreachable", key)
        return 0
    return int(total)


async def retry_after(key: str) -> int:
    """Seconds until the window for `key` ends (at least 1)."""
    try:
        ttl = await redis_client.ttl(PREFIX + key)
    except RedisError, OSError:
        return 60
    return max(int(ttl), 1)


async def reset(key: str) -> None:
    try:
        await redis_client.delete(PREFIX + key)
    except RedisError, OSError:
        logger.warning("rate limit %s not reset: Redis is unreachable", key)
