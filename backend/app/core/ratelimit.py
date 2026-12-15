"""Fixed-window rate limiting on Redis (D-022).

A window starts with the first counted hit and lasts `window_seconds`; the counter then expires.
Keys are namespaced under `rl:`.
"""

from app.core.redis import redis_client

PREFIX = "rl:"


async def hits(key: str) -> int:
    """How many hits are counted for `key` in the current window."""
    value = await redis_client.get(PREFIX + key)
    return int(value) if value else 0


async def hit(key: str, window_seconds: int) -> int:
    """Count one hit and return the new total. The window starts at the first hit."""
    async with redis_client.pipeline(transaction=True) as pipe:
        pipe.incr(PREFIX + key)
        pipe.expire(PREFIX + key, window_seconds, nx=True)
        total, _ = await pipe.execute()
    return int(total)


async def retry_after(key: str) -> int:
    """Seconds until the window for `key` ends (at least 1)."""
    ttl = await redis_client.ttl(PREFIX + key)
    return max(int(ttl), 1)


async def reset(key: str) -> None:
    await redis_client.delete(PREFIX + key)
