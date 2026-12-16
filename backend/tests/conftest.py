"""Shared test setup.

Tests run against a separate database (`<db>_test`, created and migrated on first use) and
Redis database 15, so wiping data between tests never touches development data.
They need the docker Postgres and Redis (`make up`).
"""

import asyncio
import os
import subprocess
import sys
import tempfile
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.engine import make_url

from app.core.config import Settings, get_settings

_base = Settings()
_db_url = make_url(_base.database_url)
TEST_DB = f"{_db_url.database}_test"
TEST_DATABASE_URL = _db_url.set(database=TEST_DB).render_as_string(hide_password=False)
TEST_REDIS_URL = _base.redis_url.rsplit("/", 1)[0] + "/15"

# Must happen before app.core.db / app.core.redis are imported (they connect on import).
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["REDIS_URL"] = TEST_REDIS_URL
# Uploaded covers go to a throwaway folder, never the real media/.
os.environ["MEDIA_ROOT"] = tempfile.mkdtemp(prefix="pravesh-media-")
os.environ["STORAGE_BACKEND"] = "local"
get_settings.cache_clear()

ORIGIN = get_settings().cors_origin_list[0]
TABLES = ("users", "oauth_accounts", "sessions", "events", "ticket_tiers", "promo_codes")
BACKEND_DIR = Path(__file__).resolve().parents[1]


async def _ensure_database() -> None:
    conn = await asyncpg.connect(
        host=_db_url.host,
        port=_db_url.port or 5432,
        user=_db_url.username,
        password=_db_url.password,
        database="postgres",
    )
    try:
        if not await conn.fetchval("SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB):
            await conn.execute(f'CREATE DATABASE "{TEST_DB}"')
    finally:
        await conn.close()


def pytest_sessionstart(session: pytest.Session) -> None:
    asyncio.run(_ensure_database())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        check=True,
        capture_output=True,
    )


@pytest.fixture(autouse=True)
async def clean_state() -> AsyncIterator[None]:
    """Every test starts with empty tables and an empty Redis test database."""
    from sqlalchemy import text

    from app.core.db import engine
    from app.core.redis import redis_client

    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {', '.join(TABLES)} CASCADE"))
    await redis_client.flushdb()
    yield
