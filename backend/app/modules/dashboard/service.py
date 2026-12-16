"""The organiser dashboard and overview (D-059), composed from each module's public report
functions. Every number is a SQL aggregate made by the module that owns the data; this file
only puts them side by side (and fills in days without sales)."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules import identity
from app.modules.booking import reports as booking_reports
from app.modules.booking.settlement import OrderStatus
from app.modules.events import reports as event_reports
from app.modules.events.models import EventStatus
from app.modules.events.staff import scan_access
from app.modules.payments import order_ref
from app.modules.payments import reports as payment_reports
from app.modules.tickets import checkin

MAX_DAYS = 400  # a sales chart longer than this is cut to its last MAX_DAYS days


@dataclass(frozen=True)
class Dashboard:
    event: event_reports.ReportEvent
    now: datetime
    tiers: list[event_reports.TierCounter]
    money: payment_reports.Money
    orders_by_status: list[booking_reports.StatusCount]
    sales_by_day: list[tuple[date, int]]
    checkin: checkin.Stats
    recent_orders: list[booking_reports.OrderRow]
    buyer_names: dict[uuid.UUID, str]
    refund_failed: set[uuid.UUID]
    failed_refunds: list[payment_reports.FailedRefund]
    failed_buyers: dict[uuid.UUID, uuid.UUID]


def fill_days(days: list[tuple[date, int]], last: date) -> list[tuple[date, int]]:
    """Every day from the first sale to `last` (or the last sale, if later), quiet days 0."""
    if not days:
        return []
    counts = dict(days)
    start, end = days[0][0], max(last, days[-1][0])
    start = max(start, end - timedelta(days=MAX_DAYS - 1))
    return [
        (start + timedelta(days=n), counts.get(start + timedelta(days=n), 0))
        for n in range((end - start).days + 1)
    ]


async def dashboard(
    db: AsyncSession,
    event: event_reports.ReportEvent,
    *,
    user_id: uuid.UUID,
    is_admin: bool,
    now: datetime,
) -> Dashboard:
    tz = ZoneInfo(event.timezone)
    scan_event = await scan_access(db, event.id, user_id=user_id, is_admin=is_admin)
    assert scan_event is not None  # organisers and admins may always see the door
    recent = await booking_reports.recent_orders(db, event.id)
    failed = await payment_reports.failed_refunds(db, event_id=event.id)
    failed_buyers = await booking_reports.order_buyers(db, {f.order_id for f in failed})
    names = await identity.names_for(db, {o.user_id for o in recent} | set(failed_buyers.values()))
    today = now.astimezone(tz).date()
    last_day = min(today, event.ends_at.astimezone(tz).date())
    return Dashboard(
        event=event,
        now=now,
        tiers=await event_reports.tier_counters(db, event.id),
        money=(await payment_reports.money_for_events(db, {event.id})).get(
            event.id, payment_reports.Money(0, 0, 0)
        ),
        orders_by_status=await booking_reports.order_status_counts(db, event.id),
        sales_by_day=fill_days(
            await booking_reports.sales_by_day(db, event.id, event.timezone), last_day
        ),
        checkin=await checkin.stats(db, scan_event),
        recent_orders=recent,
        buyer_names=names,
        refund_failed=await payment_reports.failed_refund_orders(db, {o.id for o in recent}),
        failed_refunds=failed,
        failed_buyers=failed_buyers,
    )


@dataclass(frozen=True)
class OverviewRow:
    event: event_reports.OverviewEvent
    net_paise: int
    upcoming: bool


@dataclass(frozen=True)
class Overview:
    rows: list[OverviewRow]
    upcoming_events: int
    upcoming_sold: int
    upcoming_capacity: int
    upcoming_net_paise: int


async def overview(db: AsyncSession, *, organiser_id: uuid.UUID | None, now: datetime) -> Overview:
    events = await event_reports.overview_events(db, organiser_id)
    money = await payment_reports.money_for_events(db, {e.id for e in events})
    rows = [
        OverviewRow(
            event=e,
            net_paise=money[e.id].net_paise if e.id in money else 0,
            upcoming=e.status == EventStatus.PUBLISHED and e.starts_at > now,
        )
        for e in events
    ]
    upcoming = [r for r in rows if r.upcoming]
    return Overview(
        rows=rows,
        upcoming_events=len(upcoming),
        upcoming_sold=sum(r.event.sold for r in upcoming),
        upcoming_capacity=sum(r.event.capacity for r in upcoming),
        upcoming_net_paise=sum(r.net_paise for r in upcoming),
    )


def status_count(d: Dashboard, status: OrderStatus) -> int:
    return next((s.orders for s in d.orders_by_status if s.status == status), 0)


__all__ = ["Dashboard", "Overview", "dashboard", "order_ref", "overview", "status_count"]
