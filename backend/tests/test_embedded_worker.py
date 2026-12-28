"""The ARQ worker inside the API process (Milestone 14, D-084, D-085).

On Render's free plan the API and the worker share one service that sleeps when idle. These
tests prove:
- the setting is off by default, and the API starts and stops the worker when it is on;
- a worker that dies is logged and restarted with a backoff, and stopping is clean;
- after a wake-up, the startup jobs catch up on everything that waited (expired holds, the
  gate's counters, emails, old sessions), even with an EMPTY Redis, and nothing is oversold;
- the API keeps answering while Redis is down;
- the Render start command runs migrations first and doesn't start the app if they fail.
"""

import asyncio
import logging
import os
import stat
import subprocess
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy import func, select

from app.core import embedded_worker
from app.core.config import Settings, get_settings
from app.core.db import SessionLocal
from app.core.redis import redis_client
from app.modules.booking import gate
from app.modules.booking.models import Order, OrderStatus
from app.modules.booking.service import SoldOutError
from app.modules.identity.models import Session
from app.modules.notify import service as notify
from app.modules.notify.models import Notification, NotificationKind, NotificationStatus
from app.worker import cron_jobs
from tests.conftest import BACKEND_DIR, ORIGIN, PASSWORD, TEST_DATABASE_URL
from tests.test_booking import NOW, body, expire, hold, make_event, make_users, tier_counts


async def wait_for(check: Any, seconds: float = 20.0) -> None:
    """Poll an async check until it is true (the worker runs on its own schedule)."""
    async with asyncio.timeout(seconds):
        while not await check():  # noqa: ASYNC110 (polling the database, not an event)
            await asyncio.sleep(0.1)


# --- The setting ------------------------------------------------------------------------


def test_embedded_worker_is_off_by_default() -> None:
    assert Settings().embedded_worker is False


def test_every_cron_catches_up_at_startup() -> None:
    """The server may sleep through any schedule (even 03:00), so every cron also runs as
    soon as the worker starts, including session cleanup."""
    jobs = cron_jobs()
    assert {j.name for j in jobs} >= {
        "cron:cleanup_expired_sessions",
        "cron:release_expired_holds",
        "cron:resync_gate",
        "cron:reconcile_payments",
        "cron:send_pending_notifications",
        "cron:send_event_reminders",
        "cron:keep_demo_events",
    }
    assert all(j.run_at_startup for j in jobs)
    # Each worker start gets fresh cron objects, so a restart catches up again.
    assert cron_jobs()[0] is not jobs[0]


async def test_the_api_starts_and_stops_the_worker_when_the_setting_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.main import app

    monkeypatch.setattr(get_settings(), "embedded_worker", True)
    async with app.router.lifespan_context(app):
        worker = embedded_worker.current()
        assert worker is not None and worker.running
    assert embedded_worker.current() is None
    assert not worker.running


async def test_the_api_has_no_worker_when_the_setting_is_off() -> None:
    from app.main import app

    async with app.router.lifespan_context(app):
        assert embedded_worker.current() is None


# --- Supervision ----------------------------------------------------------------------


class FakeWorker:
    """Stands in for arq's Worker: the first `crashes` runs fail, later ones run until
    cancelled."""

    runs = 0

    def __init__(self, crashes: int) -> None:
        self.crashes = crashes
        self.tasks: dict[str, asyncio.Task[Any]] = {}
        self.allow_pick_jobs = True
        self.main_task: asyncio.Task[None] | None = None
        self._pool = None

    async def async_run(self) -> None:
        FakeWorker.runs += 1
        if FakeWorker.runs <= self.crashes:
            raise RedisConnectionError("Redis went away")
        self.main_task = asyncio.current_task()
        await asyncio.Event().wait()


async def test_a_crashed_worker_is_logged_and_restarted_with_a_backoff(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    FakeWorker.runs = 0
    sleeps: list[float] = []

    async def fast_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        await asyncio.sleep(0)

    monkeypatch.setattr(embedded_worker, "_sleep", fast_sleep)
    supervisor = embedded_worker.EmbeddedWorker(lambda: FakeWorker(crashes=3), first_backoff=1.0)
    with caplog.at_level(logging.ERROR, logger="app.core.embedded_worker"):
        await supervisor.start()
        await wait_for(lambda: _true_when(FakeWorker.runs >= 4), seconds=5)
        assert supervisor.running
        await supervisor.stop()

    assert FakeWorker.runs == 4
    assert sleeps[:3] == [1.0, 2.0, 4.0]  # doubling backoff between restarts
    assert sum("restarting in" in r.getMessage() for r in caplog.records) == 3
    assert not supervisor.running


async def _true_when(value: bool) -> bool:
    return value


async def test_the_backoff_is_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeWorker.runs = 0
    sleeps: list[float] = []

    async def fast_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        await asyncio.sleep(0)

    monkeypatch.setattr(embedded_worker, "_sleep", fast_sleep)
    supervisor = embedded_worker.EmbeddedWorker(
        lambda: FakeWorker(crashes=10), first_backoff=1.0, max_backoff=8.0
    )
    await supervisor.start()
    await wait_for(lambda: _true_when(FakeWorker.runs >= 11), seconds=5)
    await supervisor.stop()
    assert max(sleeps) == 8.0


async def test_stopping_a_real_worker_is_clean_and_quick() -> None:
    supervisor = embedded_worker.EmbeddedWorker(embedded_worker.make_worker)
    await supervisor.start()
    await wait_for(lambda: _true_when(supervisor.worker_started), seconds=10)
    async with asyncio.timeout(5):
        await supervisor.stop()
    assert not supervisor.running


# --- Catching up after a wake-up (empty Redis) ----------------------------------------


async def _expired_session() -> uuid.UUID:
    (user_id,) = await make_users(1)
    async with SessionLocal() as db:
        s = Session(
            user_id=user_id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=NOW - timedelta(days=1),
        )
        db.add(s)
        await db.commit()
        return s.id


async def _pending_email() -> uuid.UUID:
    (user_id,) = await make_users(1)
    async with SessionLocal() as db:
        note_id = await notify.queue(
            db,
            NotificationKind.VERIFY_EMAIL,
            user_id=user_id,
            ref_id=uuid.uuid4(),
            payload={"name": "Asha", "link": "http://localhost:5180/verify-email?t=x"},
        )
        await db.commit()
    assert note_id is not None
    return note_id


@pytest.fixture
async def running_worker() -> AsyncIterator[embedded_worker.EmbeddedWorker]:
    supervisor = embedded_worker.EmbeddedWorker(embedded_worker.make_worker)
    yield supervisor
    await supervisor.stop()


async def test_after_a_wake_up_everything_catches_up_and_nothing_is_oversold(
    running_worker: embedded_worker.EmbeddedWorker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "redis_gate_enabled", True)
    # While the server slept: 10 seats, 6 of them in holds that ran out, plus an email that
    # was never sent and a session that expired.
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    sleepers = await make_users(6)
    holds = [await hold(b, body(event, [(tier, 1)])) for b in sleepers]
    for order in holds:
        await expire(order)
    note_id = await _pending_email()
    session_id = await _expired_session()
    # Render Key Value has no persistence: Redis wakes up empty.
    await redis_client.flushdb()
    assert await tier_counts(tier) == (6, 0)

    await running_worker.start()

    async def caught_up() -> bool:
        async with SessionLocal() as db:
            pending = await db.scalar(
                select(func.count())
                .select_from(Order)
                .where(Order.status == OrderStatus.PENDING_PAYMENT)
            )
            note = await db.get(Notification, note_id)
            session = await db.get(Session, session_id)
        counter = await redis_client.get(gate.key(tier.id))
        return (
            pending == 0
            and note is not None
            and note.status == NotificationStatus.SENT
            and session is None
            and counter is not None
        )

    await wait_for(caught_up)
    assert await tier_counts(tier) == (0, 0)
    assert int(await redis_client.get(gate.key(tier.id)) or -1) == 10

    # 30 buyers race for the 10 seats the holds gave back: exactly 10 win.
    buyers = await make_users(30)
    results = await asyncio.gather(
        *(hold(b, body(event, [(tier, 1)])) for b in buyers), return_exceptions=True
    )
    won = [r for r in results if isinstance(r, Order)]
    assert len(won) == 10
    assert all(isinstance(r, SoldOutError) for r in results if not isinstance(r, Order))
    assert await tier_counts(tier) == (10, 0)


async def test_checkout_never_oversells_before_the_worker_has_caught_up(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The first request after a wake-up can beat the worker: with no gate counters and
    expired holds still in place, Postgres decides, and checkout frees expired holds
    inline (D-035)."""
    monkeypatch.setattr(get_settings(), "redis_gate_enabled", True)
    event, (tier,) = await make_event(tiers=[{"quantity": 5}])
    for order in [await hold(b, body(event, [(tier, 1)])) for b in await make_users(5)]:
        await expire(order)
    await redis_client.flushdb()

    results = await asyncio.gather(
        *(hold(b, body(event, [(tier, 1)])) for b in await make_users(20)),
        return_exceptions=True,
    )
    assert sum(isinstance(r, Order) for r in results) == 5
    assert await tier_counts(tier) == (5, 0)


# --- Redis down: the API keeps serving -------------------------------------------------


@pytest.fixture
def redis_down(monkeypatch: pytest.MonkeyPatch) -> None:
    async def broken(*args: Any, **kwargs: Any) -> Any:
        raise RedisConnectionError("Error 111 connecting to redis")

    for name in ("get", "set", "ttl", "delete", "getdel", "incr", "expire", "ping"):
        monkeypatch.setattr(redis_client, name, broken)

    real_pipeline = redis_client.pipeline

    def broken_pipeline(*args: Any, **kwargs: Any) -> Any:
        pipe = real_pipeline(*args, **kwargs)
        pipe.execute = broken  # type: ignore[method-assign]
        return pipe

    monkeypatch.setattr(redis_client, "pipeline", broken_pipeline)


async def test_sign_up_log_in_and_browsing_work_while_redis_is_down(redis_down: None) -> None:
    from app.main import app

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers={"Origin": ORIGIN}
    ) as c:
        email = f"r{uuid.uuid4().hex[:8]}@example.com"
        r = await c.post(
            "/api/auth/register", json={"email": email, "password": PASSWORD, "name": "Asha"}
        )
        assert r.status_code == 201, r.text
        c.cookies.clear()
        r = await c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        assert (await c.get("/api/events")).status_code == 200
        assert (await c.get("/api/auth/me")).status_code == 200


# --- The Render start command ------------------------------------------------------------


START = BACKEND_DIR / "start.sh"


def _fake_uvicorn(tmp_path: Path) -> Path:
    """A stand-in `uvicorn` that records its arguments instead of serving."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "uvicorn"
    fake.write_text(f'#!/bin/sh\necho "$@" > "{tmp_path}/uvicorn-args"\n')
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    return bin_dir


def _run_start(tmp_path: Path, database_url: str) -> subprocess.CompletedProcess[str]:
    env = {
        **os.environ,
        "PATH": f"{_fake_uvicorn(tmp_path)}:{BACKEND_DIR / '.venv' / 'bin'}:{os.environ['PATH']}",
        "DATABASE_URL": database_url,
        "PORT": "10000",
    }
    return subprocess.run(
        ["sh", str(START)],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


def test_start_runs_migrations_then_one_uvicorn_worker_on_port(tmp_path: Path) -> None:
    result = _run_start(tmp_path, TEST_DATABASE_URL)
    assert result.returncode == 0, result.stderr
    args = (tmp_path / "uvicorn-args").read_text()
    assert "app.main:app" in args
    assert "--port 10000" in args
    assert "--workers 1" in args


def test_start_does_not_start_the_app_when_a_migration_fails(tmp_path: Path) -> None:
    # Nothing listens on port 1: the migration can't run.
    result = _run_start(tmp_path, "postgresql+asyncpg://pravesh:pravesh@127.0.0.1:1/pravesh_test")
    assert result.returncode != 0
    assert not (tmp_path / "uvicorn-args").exists()
    assert "not starting" in result.stderr
