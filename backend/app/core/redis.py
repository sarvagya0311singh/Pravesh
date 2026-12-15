"""Async Redis client shared by the API (rate limiting, later the fast gate)."""

from redis.asyncio import Redis

from app.core.config import get_settings

redis_client: Redis = Redis.from_url(get_settings().redis_url, decode_responses=True)
