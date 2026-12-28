"""ARQ background worker. Run with: uv run arq app.worker.WorkerSettings"""

import logging
from typing import Any, ClassVar

from arq import cron
from arq.connections import RedisSettings

from app.core.config import get_settings
from app.demo import ensure_demo_events
from app.modules.booking.jobs import release_expired_holds, resync_gate
from app.modules.events.timeutil import now_utc
from app.modules.identity.jobs import cleanup_expired_sessions
from app.modules.notify.jobs import deliver_notification, send_pending_notifications
from app.modules.payments.jobs import reconcile_payments, refund_payment
from app.modules.tickets.jobs import send_event_reminders

logger = logging.getLogger(__name__)


async def noop(ctx: dict[str, Any]) -> str:
    """Example job that does nothing. Enqueue with: await pool.enqueue_job("noop")."""
    logger.info("noop job ran (try %s)", ctx.get("job_try"))
    return "ok"


async def keep_demo_events(ctx: dict[str, Any]) -> int:
    """Daily and at startup (D-077): keep the demo site's sample events upcoming. Does
    nothing unless DEMO_MODE is on."""
    return await ensure_demo_events(now=now_utc())


# The embedded worker (EMBEDDED_WORKER, D-085) runs fewer jobs at once: it shares 512 MB
# and a tenth of a CPU with the API.
EMBEDDED_MAX_JOBS = 4


def cron_jobs() -> list[Any]:
    """The schedule, as fresh objects for each worker start (arq stores each cron's next run
    on the object, so a restarted worker catches up again).

    Every cron also runs at startup: on Render's free plan the service sleeps when idle and
    may miss any schedule, so each wake-up catches up on holds, the gate, payments, emails,
    reminders, demo events and old sessions (D-084)."""
    return [
        # Daily at 03:00 UTC (08:30 IST), a quiet hour, and at startup (the server may never
        # be awake at 03:00).
        cron(cleanup_expired_sessions, hour={3}, minute={0}, run_at_startup=True, unique=True),
        # Seat holds (D-035): every 30 seconds. Checkout also releases inline, so a late
        # worker never makes seats look sold out.
        cron(release_expired_holds, second={0, 30}, run_at_startup=True, unique=True),
        # The Redis fast gate (D-067): every 30 seconds, counters are set from Postgres.
        cron(resync_gate, second={5, 35}, run_at_startup=True, unique=True),
        # Payments (D-041): every 2 minutes, ask Razorpay about holds whose webhook may have
        # been missed (and re-queue lost refund jobs).
        cron(
            reconcile_payments,
            minute=set(range(0, 60, 2)),
            second={15},
            run_at_startup=True,
            unique=True,
        ),
        # Emails (D-050): every 30 seconds, send anything pending and due (a lost job, or a
        # retry after backoff). New emails are also sent at once by deliver_notification.
        cron(send_pending_notifications, second={10, 40}, run_at_startup=True, unique=True),
        # Reminders (Milestone 11): every 10 minutes, for events starting within 24 hours.
        # Each is sent once (unique ref_id), so overlapping runs are harmless.
        cron(
            send_event_reminders,
            minute=set(range(0, 60, 10)),
            second={20},
            run_at_startup=True,
            unique=True,
        ),
        # Demo mode (D-077): daily at 00:30 UTC (06:00 IST) and at startup. Only adds events.
        cron(keep_demo_events, hour={0}, minute={30}, run_at_startup=True, unique=True),
    ]


FUNCTIONS: list[Any] = [
    noop,
    cleanup_expired_sessions,
    release_expired_holds,
    resync_gate,
    reconcile_payments,
    refund_payment,
    deliver_notification,
    send_pending_notifications,
    send_event_reminders,
    keep_demo_events,
]


class WorkerSettings:
    """The separate worker process (development and docker-compose.prod.yml)."""

    functions: ClassVar[list[Any]] = FUNCTIONS
    cron_jobs: ClassVar[list[Any]] = cron_jobs()
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
