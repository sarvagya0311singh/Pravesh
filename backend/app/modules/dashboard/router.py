"""Organiser dashboard API (Milestone 9). The event's organiser and admins only (D-059,
D-060, D-061): check-in staff and buyers get 403 (their role), other organisers 404.

- GET  /api/organiser/overview                                 events with numbers, totals
- GET  /api/organiser/events/{id}/dashboard                    one event's numbers
- GET  /api/organiser/events/{id}/attendees                    one row per ticket, paged
- GET  /api/organiser/events/{id}/exports/attendees.csv        streamed CSV
- GET  /api/organiser/events/{id}/exports/orders.csv           streamed CSV
- POST /api/organiser/events/{id}/orders/{order_id}/refund     full refund, with a reason
- POST /api/organiser/events/{id}/orders/{order_id}/refund/retry   after a failed refund
"""

import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, BeforeValidator, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.db import get_session
from app.core.errors import NotFoundError
from app.modules import identity
from app.modules.booking import reports as booking_reports
from app.modules.booking.settlement import OrderStatus
from app.modules.dashboard import exports, service
from app.modules.dashboard.models import ExportLog
from app.modules.events import reports as event_reports
from app.modules.events.timeutil import now_utc
from app.modules.identity import Role, User, require_role
from app.modules.payments import order_ref, refunds
from app.modules.tickets import attendees
from app.modules.tickets.checkin_router import StatsOut
from app.modules.tickets.models import TicketStatus

router = APIRouter(prefix="/api/organiser", tags=["organiser dashboard"])

Manager = Annotated[User, Depends(require_role(Role.ORGANISER, Role.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_session)]

EXPORT_WINDOW_SECONDS = 3600


async def _event(db: AsyncSession, event_id: uuid.UUID, user: User) -> event_reports.ReportEvent:
    event = await event_reports.organiser_event(
        db, event_id, user_id=user.id, is_admin=user.role == Role.ADMIN
    )
    if event is None:
        raise NotFoundError("Event not found.")
    return event


# --- Overview -----------------------------------------------------------------------------


class OverviewEventOut(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    status: str
    starts_at: datetime
    timezone: str
    sold: int
    capacity: int
    net_paise: int
    upcoming: bool


class UpcomingOut(BaseModel):
    events: int
    sold: int
    capacity: int
    net_paise: int


class OverviewOut(BaseModel):
    events: list[OverviewEventOut]
    upcoming: UpcomingOut


@router.get("/overview")
async def overview(user: Manager, db: Db, all: bool = False) -> OverviewOut:
    """My events (admins: everyone's with ?all=true) with sold / capacity and net revenue,
    plus totals across upcoming events."""
    everyone = all and user.role == Role.ADMIN
    data = await service.overview(db, organiser_id=None if everyone else user.id, now=now_utc())
    return OverviewOut(
        events=[
            OverviewEventOut(
                id=r.event.id,
                slug=r.event.slug,
                title=r.event.title,
                status=r.event.status.value,
                starts_at=r.event.starts_at,
                timezone=r.event.timezone,
                sold=r.event.sold,
                capacity=r.event.capacity,
                net_paise=r.net_paise,
                upcoming=r.upcoming,
            )
            for r in data.rows
        ],
        upcoming=UpcomingOut(
            events=data.upcoming_events,
            sold=data.upcoming_sold,
            capacity=data.upcoming_capacity,
            net_paise=data.upcoming_net_paise,
        ),
    )


# --- Event dashboard ----------------------------------------------------------------------


class DashEventOut(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    status: str
    starts_at: datetime
    ends_at: datetime
    timezone: str
    has_started: bool
    # Refunding now gives the seats back for sale (the event hasn't started, D-061).
    refund_returns_seats: bool


class TierOut(BaseModel):
    id: uuid.UUID
    name: str
    price_paise: int
    quantity: int
    sold: int
    held: int
    remaining: int


class TotalsOut(BaseModel):
    quantity: int
    sold: int
    held: int
    remaining: int


class MoneyOut(BaseModel):
    gross_paise: int
    refunded_paise: int
    refunding_paise: int
    net_paise: int


class StatusCountOut(BaseModel):
    status: OrderStatus
    orders: int
    tickets: int


class DayOut(BaseModel):
    date: date
    tickets: int


class RecentOrderOut(BaseModel):
    id: uuid.UUID
    ref: str
    status: OrderStatus
    buyer_name: str
    tickets: int
    tiers: str
    total_paise: int
    paid_at: datetime | None
    refund_reason: str | None
    refund_failed: bool


class FailedRefundOut(BaseModel):
    order_id: uuid.UUID
    ref: str
    buyer_name: str
    amount_paise: int
    failed_at: datetime | None
    attempts: int


class RefundsOut(BaseModel):
    pending: int
    refunded: int
    failed: list[FailedRefundOut]


class DashboardOut(BaseModel):
    event: DashEventOut
    tiers: list[TierOut]
    totals: TotalsOut
    money: MoneyOut
    orders_by_status: list[StatusCountOut]
    sales_by_day: list[DayOut]
    checkin: StatsOut
    recent_orders: list[RecentOrderOut]
    refunds: RefundsOut


def _failed_buyer(d: service.Dashboard, order_id: uuid.UUID) -> str:
    buyer = d.failed_buyers.get(order_id)
    return d.buyer_names.get(buyer, "") if buyer else ""


@router.get("/events/{event_id}/dashboard")
async def event_dashboard(event_id: uuid.UUID, user: Manager, db: Db) -> DashboardOut:
    event = await _event(db, event_id, user)
    now = now_utc()
    d = await service.dashboard(
        db, event, user_id=user.id, is_admin=user.role == Role.ADMIN, now=now
    )
    return DashboardOut(
        event=DashEventOut(
            id=event.id,
            slug=event.slug,
            title=event.title,
            status=event.status.value,
            starts_at=event.starts_at,
            ends_at=event.ends_at,
            timezone=event.timezone,
            has_started=now >= event.starts_at,
            refund_returns_seats=now < event.starts_at,
        ),
        tiers=[TierOut(**t.__dict__) for t in d.tiers],
        totals=TotalsOut(
            quantity=sum(t.quantity for t in d.tiers),
            sold=sum(t.sold for t in d.tiers),
            held=sum(t.held for t in d.tiers),
            remaining=sum(t.remaining for t in d.tiers),
        ),
        money=MoneyOut(
            gross_paise=d.money.gross_paise,
            refunded_paise=d.money.refunded_paise,
            refunding_paise=d.money.refunding_paise,
            net_paise=d.money.net_paise,
        ),
        orders_by_status=[
            StatusCountOut(status=s.status, orders=s.orders, tickets=s.tickets)
            for s in d.orders_by_status
        ],
        sales_by_day=[DayOut(date=day, tickets=n) for day, n in d.sales_by_day],
        checkin=StatsOut.model_validate(d.checkin, from_attributes=True),
        recent_orders=[
            RecentOrderOut(
                id=o.id,
                ref=order_ref(o.id),
                status=o.status,
                buyer_name=d.buyer_names.get(o.user_id, ""),
                tickets=o.tickets,
                tiers=o.tiers,
                total_paise=o.total_paise,
                paid_at=o.paid_at,
                refund_reason=o.refund_reason,
                refund_failed=o.id in d.refund_failed,
            )
            for o in d.recent_orders
        ],
        refunds=RefundsOut(
            pending=service.status_count(d, OrderStatus.REFUND_PENDING),
            refunded=service.status_count(d, OrderStatus.REFUNDED),
            failed=[
                FailedRefundOut(
                    order_id=f.order_id,
                    ref=order_ref(f.order_id),
                    buyer_name=_failed_buyer(d, f.order_id),
                    amount_paise=f.amount_paise,
                    failed_at=f.failed_at,
                    attempts=f.attempts,
                )
                for f in d.failed_refunds
            ],
        ),
    )


# --- Attendees ----------------------------------------------------------------------------


class AttendeeOut(BaseModel):
    id: uuid.UUID
    code: str
    tier_id: uuid.UUID | None
    tier_name: str
    status: TicketStatus
    void_reason: str | None
    checked_in_at: datetime | None
    checked_in_by: str | None
    buyer_name: str
    buyer_email: str
    order_id: uuid.UUID
    order_ref: str
    order_status: OrderStatus
    order_total_paise: int
    order_tickets: int
    paid_at: datetime | None


class AttendeePage(BaseModel):
    items: list[AttendeeOut]
    total: int
    page: int
    per_page: int


@router.get("/events/{event_id}/attendees")
async def list_attendees(
    event_id: uuid.UUID,
    user: Manager,
    db: Db,
    q: Annotated[str | None, Query(max_length=100)] = None,
    tier: uuid.UUID | None = None,
    status_: Annotated[TicketStatus | None, Query(alias="status")] = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AttendeePage:
    event = await _event(db, event_id, user)
    total, tickets = await attendees.attendee_page(
        db,
        event.id,
        attendees.AttendeeFilter(q=q, tier_id=tier, status=status_),
        page=page,
        per_page=per_page,
    )
    contacts = await identity.emails_for(db, {t.user_id for t in tickets})
    scanners = await identity.names_for(db, {t.checked_in_by for t in tickets if t.checked_in_by})
    orders = await booking_reports.orders_by_id(db, {t.order_id for t in tickets})
    items = []
    for t in tickets:
        buyer = contacts.get(t.user_id)
        order = orders[t.order_id]
        items.append(
            AttendeeOut(
                id=t.id,
                code=t.code,
                tier_id=t.tier_id,
                tier_name=t.tier_name,
                status=t.status,
                void_reason=t.void_reason,
                checked_in_at=t.checked_in_at,
                checked_in_by=scanners.get(t.checked_in_by) if t.checked_in_by else None,
                buyer_name=buyer.name if buyer else "",
                buyer_email=buyer.email if buyer else "",
                order_id=t.order_id,
                order_ref=order_ref(t.order_id),
                order_status=order.status,
                order_total_paise=order.total_paise,
                order_tickets=order.tickets,
                paid_at=order.paid_at,
            )
        )
    return AttendeePage(items=items, total=total, page=page, per_page=per_page)


# --- CSV exports --------------------------------------------------------------------------


async def _export(
    db: AsyncSession, event_id: uuid.UUID, user: User, kind: str
) -> tuple[event_reports.ReportEvent, uuid.UUID]:
    event = await _event(db, event_id, user)
    key = f"export:{user.id}"
    if await ratelimit.hit(key, EXPORT_WINDOW_SECONDS) > exports.EXPORTS_PER_HOUR:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "You've downloaded a lot of exports this hour. Try again later.",
            headers={"Retry-After": str(await ratelimit.retry_after(key))},
        )
    log = ExportLog(event_id=event.id, user_id=user.id, kind=kind)
    db.add(log)
    await db.commit()
    return event, log.id


def _csv(body: object, name: str) -> StreamingResponse:
    return StreamingResponse(
        body,  # type: ignore[arg-type]
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/events/{event_id}/exports/attendees.csv")
async def export_attendees(event_id: uuid.UUID, user: Manager, db: Db) -> StreamingResponse:
    event, log_id = await _export(db, event_id, user, "attendees")
    return _csv(
        exports.attendee_csv(event, log_id), exports.file_name(event, "attendees", now_utc())
    )


@router.get("/events/{event_id}/exports/orders.csv")
async def export_orders(event_id: uuid.UUID, user: Manager, db: Db) -> StreamingResponse:
    event, log_id = await _export(db, event_id, user, "orders")
    return _csv(exports.order_csv(event, log_id), exports.file_name(event, "orders", now_utc()))


# --- Refunds ------------------------------------------------------------------------------


def _reason(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class RefundIn(BaseModel):
    reason: Annotated[str, BeforeValidator(_reason), Field(min_length=1, max_length=200)]


class RefundOut(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    tickets_voided: int
    seats_returned: bool
    promo_returned: bool


class RetryOut(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus


@router.post("/events/{event_id}/orders/{order_id}/refund")
async def refund_order(
    event_id: uuid.UUID, order_id: uuid.UUID, body: RefundIn, user: Manager, db: Db
) -> RefundOut:
    event = await _event(db, event_id, user)
    await db.commit()  # end the read before the refund's own transaction
    started = await refunds.refund_order(
        db,
        event_id=event.id,
        order_id=order_id,
        by=user.id,
        reason=body.reason,
        event_starts_at=event.starts_at,
        now=now_utc(),
    )
    await refunds.after_commit(db, started.payment_ids)
    return RefundOut(
        order_id=started.order_id,
        status=started.status,
        tickets_voided=started.tickets_voided,
        seats_returned=started.seats_returned,
        promo_returned=started.promo_returned,
    )


@router.post("/events/{event_id}/orders/{order_id}/refund/retry")
async def retry_refund(event_id: uuid.UUID, order_id: uuid.UUID, user: Manager, db: Db) -> RetryOut:
    event = await _event(db, event_id, user)
    await db.commit()
    payment_ids = await refunds.retry_refund(
        db, event_id=event.id, order_id=order_id, now=now_utc()
    )
    await refunds.after_commit(db, payment_ids)
    return RetryOut(order_id=order_id, status=OrderStatus.REFUND_PENDING)
