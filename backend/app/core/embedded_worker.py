"""The ARQ worker inside the API process (EMBEDDED_WORKER, Milestone 14, D-084, D-085).

Render's free plan has no background workers, so on that plan one web service runs both: the
FastAPI lifespan starts this supervisor, which runs arq's Worker as a task on the API's
event loop, and stops it on shutdown. Development and docker-compose.prod.yml keep their
separate worker (`arq app.worker.WorkerSettings`), with the setting off.

- If the worker stops unexpectedly (Redis gone, a bug), it is logged and started again after
  1, 2, 4 ... seconds, at most a minute apart. The API keeps serving meanwhile: every job
  also has a cron that finds its work in Postgres, so work is only delayed.
- Each start uses fresh cron objects, so the startup jobs catch up after every wake-up
  (app/worker.py `cron_jobs`).
- uvicorn owns SIGTERM: the worker doesn't install signal handlers. On shutdown the
  supervisor stops picking jobs, gives running jobs a few seconds to finish (each job is one
  transaction, and its cron would redo anything cut short), then cancels and closes.
"""

import asyncio
import contextlib
import logging
from collections.abc import Callable
from typing import Any, Protocol

logger = logging.getLogger(__name__)

# A worker that ran this long before dying was healthy: the backoff starts again from the
# first step.
HEALTHY_RUN_SECONDS = 300.0
STOP_GRACE_SECONDS = 5.0


async def _sleep(seconds: float) -> None:
    """The backoff wait (replaced in tests)."""
    await asyncio.sleep(seconds)


class WorkerLike(Protocol):
    tasks: dict[str, asyncio.Task[Any]]
    allow_pick_jobs: bool
    main_task: asyncio.Task[None] | None

    async def async_run(self) -> None: ...


def make_worker() -> Any:
    """arq's Worker with the app's jobs, sized for a shared 512 MB / 0.1 CPU service."""
    from arq.connections import RedisSettings
    from arq.worker import Worker

    from app.core.config import get_settings
    from app.worker import EMBEDDED_MAX_JOBS, FUNCTIONS, cron_jobs

    return Worker(
        functions=FUNCTIONS,
        cron_jobs=cron_jobs(),
        redis_settings=RedisSettings.from_dsn(get_settings().redis_url),
        handle_signals=False,
        max_jobs=EMBEDDED_MAX_JOBS,
    )


class EmbeddedWorker:
    def __init__(
        self,
        factory: Callable[[], WorkerLike],
        *,
        first_backoff: float = 1.0,
        max_backoff: float = 60.0,
    ) -> None:
        self._factory = factory
        self._first_backoff = first_backoff
        self._max_backoff = max_backoff
        self._task: asyncio.Task[None] | None = None
        self._worker: WorkerLike | None = None
        self._stopping = False
        self.worker_started = False

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        self._stopping = False
        self._task = asyncio.create_task(self._supervise(), name="embedded-arq-worker")

    async def _supervise(self) -> None:
        loop = asyncio.get_running_loop()
        backoff = self._first_backoff
        while not self._stopping:
            worker = self._factory()
            self._worker = worker
            started = loop.time()
            self.worker_started = True
            try:
                await worker.async_run()
                problem = "stopped unexpectedly"
            except asyncio.CancelledError:
                if self._stopping:
                    return
                problem = "was cancelled unexpectedly"
            except Exception as exc:
                problem = f"crashed ({type(exc).__name__}: {exc})"
            finally:
                await _close(worker)
            if self._stopping:
                return
            if loop.time() - started >= HEALTHY_RUN_SECONDS:
                backoff = self._first_backoff
            logger.error("embedded worker %s; restarting in %.0f seconds", problem, backoff)
            await _sleep(backoff)
            backoff = min(backoff * 2, self._max_backoff)

    async def stop(self) -> None:
        """Stop picking jobs, let running ones finish briefly, then cancel and close."""
        self._stopping = True
        task, worker = self._task, self._worker
        if task is None:
            return
        if worker is not None:
            worker.allow_pick_jobs = False
            running = [t for t in worker.tasks.values() if not t.done()]
            if running:
                await asyncio.wait(running, timeout=STOP_GRACE_SECONDS)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        self._task = None
        logger.info("embedded worker stopped")


async def _close(worker: WorkerLike) -> None:
    """Cancel what is still running and close the worker's Redis connections, without ever
    raising (it runs while the supervisor itself may be cancelled)."""
    for t in worker.tasks.values():
        if not t.done():
            t.cancel()
    if worker.main_task is not None and not worker.main_task.done():
        worker.main_task.cancel()
    pool = getattr(worker, "_pool", None)  # arq keeps its pool private
    if pool is not None:
        with contextlib.suppress(Exception):
            await pool.aclose()
        worker._pool = None  # type: ignore[attr-defined]


_current: EmbeddedWorker | None = None


def current() -> EmbeddedWorker | None:
    """The running embedded worker, if the API started one."""
    return _current


async def start_embedded() -> None:
    global _current
    _configure_logging()
    _current = EmbeddedWorker(make_worker)
    await _current.start()
    logger.info("embedded worker started")


async def stop_embedded() -> None:
    global _current
    if _current is not None:
        await _current.stop()
        _current = None


def _configure_logging() -> None:
    """uvicorn only configures its own loggers. Show the app's and arq's INFO lines (job
    runs, restarts) in the platform's log view."""
    for name in ("app", "arq"):
        log = logging.getLogger(name)
        if not log.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
            log.addHandler(handler)
            log.setLevel(logging.INFO)
            log.propagate = False  # alembic's logging setup also prints the root logger
