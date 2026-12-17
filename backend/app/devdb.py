"""Reset a throwaway database for the load test and the end-to-end tests (development only).

    uv run python -m app.devdb reset

Creates the database named in DATABASE_URL if it's missing, migrates it to the latest
version and empties every table, then empties the Redis database in REDIS_URL. Because it
deletes everything, it refuses any database whose name doesn't end in _loadtest or _e2e, any
Redis database below 10 (development uses 0, the test suite 15) and APP_ENV=production.
"""

import asyncio
import subprocess
import sys
from pathlib import Path

import asyncpg
from sqlalchemy import text
from sqlalchemy.engine import make_url

import app.main  # noqa: F401  (registers every model)
from app.core.config import get_settings
from app.core.db import Base, engine
from app.core.redis import redis_client

BACKEND_DIR = Path(__file__).resolve().parents[1]
THROWAWAY_SUFFIXES = ("_loadtest", "_e2e")


def refusal() -> str | None:
    """Why this environment must not be reset, or None if it's a throwaway one."""
    settings = get_settings()
    database = make_url(settings.database_url).database or ""
    redis_db = settings.redis_url.rstrip("/").rsplit("/", 1)[-1]
    if settings.app_env == "production":
        return "APP_ENV is production."
    if not database.endswith(THROWAWAY_SUFFIXES):
        return f"the database {database!r} doesn't end in _loadtest or _e2e."
    if not redis_db.isdigit() or int(redis_db) < 10:
        return f"Redis database {redis_db!r} isn't a throwaway one (10 or above)."
    return None


async def reset() -> None:
    url = make_url(get_settings().database_url)
    conn = await asyncpg.connect(
        host=url.host,
        port=url.port or 5432,
        user=url.username,
        password=url.password,
        database="postgres",
    )
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", url.database):
            await conn.execute(f'CREATE DATABASE "{url.database}"')
    finally:
        await conn.close()
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        check=True,
        capture_output=True,
    )
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with engine.begin() as db:
        await db.execute(text(f"TRUNCATE {tables} CASCADE"))
    await redis_client.flushdb()


async def _main() -> None:
    try:
        await reset()
    finally:
        await redis_client.aclose()
        await engine.dispose()
    print(f"Database {make_url(get_settings().database_url).database} is ready and empty.")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] != "reset":
        sys.exit("Usage: python -m app.devdb reset")
    if why := refusal():
        sys.exit(f"Refusing to reset: {why}")
    asyncio.run(_main())
