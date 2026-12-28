"""Async Redis client shared by the API (rate limiting, later the fast gate)."""

from redis.asyncio import Redis

from app.core.config import get_settings

# Short timeouts: if Redis is down (or Render's Key Value is restarting) a request waits at
# most about a second for it, then carries on without it (rate limits fail open, the gate
# falls back to Postgres, queued jobs wait for their cron).
redis_client: Redis = Redis.from_url(
    get_settings().redis_url,
    decode_responses=True,
    socket_connect_timeout=1.0,
    socket_timeout=1.0,
    health_check_interval=30,
)
