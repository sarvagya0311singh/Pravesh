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
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from pathlib import Path

import asyncpg
import pytest
import respx
from httpx import ASGITransport, AsyncClient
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
# Fake Razorpay test keys: tests never call Razorpay (respx answers instead), and a
# developer's real keys in .env are never used by the test suite.
os.environ["RAZORPAY_KEY_ID"] = "rzp_test_PRAVESHTESTS"
os.environ["RAZORPAY_KEY_SECRET"] = "test_key_secret"
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "whsec_test_only"
# Emails never leave the machine in tests: no Resend key (a developer's real key in .env is
# ignored) and the development outbox goes to a throwaway folder.
os.environ["RESEND_API_KEY"] = ""
os.environ["EMAIL_OUTBOX_DIR"] = tempfile.mkdtemp(prefix="pravesh-outbox-")
# A fixed, test-only ticket signing key (D-049), so no key file is ever written by tests.
os.environ["TICKET_SIGNING_KEY"] = "2osYCqKTmVN7PHG_eytN83QxJyStX4wxMUFA60Scu-8="
os.environ["TICKET_KEY_ID"] = "1"
get_settings.cache_clear()

ORIGIN = get_settings().cors_origin_list[0]
TABLES = (
    "users",
    "oauth_accounts",
    "sessions",
    "events",
    "ticket_tiers",
    "promo_codes",
    "orders",
    "order_items",
    "payments",
    "webhook_events",
    "tickets",
    "notifications",
    "auth_tokens",
    "event_staff",
    "staff_invites",
    "ticket_checkins",
    "export_logs",
    "media_files",
)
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


@pytest.fixture(autouse=True)
def deliveries(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    """Email delivery jobs are recorded here instead of going to Redis; tests that care run
    `notify.service.deliver` themselves (as the worker would)."""
    from app.modules.notify import service as notify_service

    queued: list[uuid.UUID] = []

    async def fake_enqueue(notification_id: uuid.UUID) -> None:
        queued.append(notification_id)

    monkeypatch.setattr(notify_service, "enqueue_delivery", fake_enqueue)
    return queued


PASSWORD = "correct horse battery"
ClientFactory = Callable[[str], Awaitable[AsyncClient]]


@pytest.fixture
async def make_client() -> AsyncIterator[ClientFactory]:
    """make_client('organiser' | 'buyer' | 'admin' | 'anon') -> a client with its own
    cookies; every role but 'anon' is registered and logged in."""
    from app.core.db import SessionLocal
    from app.main import app
    from app.modules.identity import service as identity_service

    clients: list[AsyncClient] = []
    counter = iter(range(100))

    async def make(role: str) -> AsyncClient:
        c = AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": ORIGIN}
        )
        clients.append(c)
        if role == "anon":
            return c
        email = f"{role}{next(counter)}@example.com"
        resp = await c.post(
            "/api/auth/register", json={"name": role.title(), "email": email, "password": PASSWORD}
        )
        assert resp.status_code == 201, resp.text
        if role == "organiser":
            r = await c.post("/api/me/organiser", json={"organiser_name": "Live Co"})
            assert r.status_code == 200
        if role == "admin":
            async with SessionLocal() as db:
                await identity_service.create_or_promote_admin(
                    db, email=email, name=None, password=None
                )
        return c

    yield make
    for c in clients:
        await c.aclose()


# --- Shared by the payment and ticket tests ----------------------------------------------

RAZORPAY_API = "https://api.razorpay.com/v1"


@pytest.fixture
def rzp() -> Iterator[respx.MockRouter]:
    """A fake Razorpay. Any call without a matching route fails the test."""
    with respx.mock(base_url=RAZORPAY_API, assert_all_called=False) as router:
        yield router


@pytest.fixture
def refunds(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    """Captures refund jobs instead of sending them to Redis; tests run them by hand."""
    from app.modules.payments import service as payments

    queued: list[uuid.UUID] = []

    async def fake_enqueue(payment_id: uuid.UUID) -> None:
        queued.append(payment_id)

    monkeypatch.setattr(payments, "enqueue_refund", fake_enqueue)
    return queued


@pytest.fixture
async def server() -> AsyncIterator[AsyncClient]:
    """A client like Razorpay's servers: no cookies and no Origin header."""
    from app.main import app

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
