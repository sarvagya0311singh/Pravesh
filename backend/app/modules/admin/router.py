"""Minimal admin API (D-063), for admins only (others 403, visitors 401).

- GET  /api/admin/users?q=            search by email or name
- POST /api/admin/users/{id}/suspend  logs the account out everywhere; login refused
- POST /api/admin/users/{id}/reactivate
- GET  /api/admin/events              every event with its organiser and status
- GET  /api/admin/attention           payments held for review, failed refunds, failed emails
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules import identity
from app.modules.booking import reports as booking_reports
from app.modules.events import reports as event_reports
from app.modules.identity import Role, User, require_role
from app.modules.identity import admin as identity_admin
from app.modules.notify import reports as notify_reports
from app.modules.payments import order_ref
from app.modules.payments import reports as payment_reports

router = APIRouter(prefix="/api/admin", tags=["admin"])

Admin = Annotated[User, Depends(require_role(Role.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_session)]


class AdminUserOut(BaseModel):
    id: uuid.UUID
    name: str
    email: str
    role: Role
    is_active: bool
    created_at: datetime


class UsersOut(BaseModel):
    items: list[AdminUserOut]


@router.get("/users")
async def search_users(
    user: Admin, db: Db, q: Annotated[str, Query(max_length=100)] = ""
) -> UsersOut:
    found = await identity_admin.search_users(db, q)
    return UsersOut(items=[AdminUserOut(**u.__dict__) for u in found])


@router.post("/users/{user_id}/suspend")
async def suspend(user_id: uuid.UUID, user: Admin, db: Db) -> AdminUserOut:
    changed = await identity_admin.set_active(db, user_id, active=False, by=user.id)
    return AdminUserOut(**changed.__dict__)


@router.post("/users/{user_id}/reactivate")
async def reactivate(user_id: uuid.UUID, user: Admin, db: Db) -> AdminUserOut:
    changed = await identity_admin.set_active(db, user_id, active=True, by=user.id)
    return AdminUserOut(**changed.__dict__)


class AdminEventOut(BaseModel):
    id: uuid.UUID
    slug: str
    title: str
    status: str
    starts_at: datetime
    timezone: str
    city: str
    organiser_name: str


class EventsOut(BaseModel):
    items: list[AdminEventOut]


@router.get("/events")
async def all_events(user: Admin, db: Db) -> EventsOut:
    events = await event_reports.all_events(db)
    names = await identity.names_for(db, {e.organiser_id for e in events})
    return EventsOut(
        items=[
            AdminEventOut(
                id=e.id,
                slug=e.slug,
                title=e.title,
                status=e.status.value,
                starts_at=e.starts_at,
                timezone=e.timezone,
                city=e.city,
                organiser_name=names.get(e.organiser_id, ""),
            )
            for e in events
        ]
    )


class ReviewOut(BaseModel):
    payment_id: uuid.UUID
    razorpay_payment_id: str
    order_id: uuid.UUID
    order_ref: str
    event_id: uuid.UUID
    event_title: str
    amount_paise: int
    currency: str
    review_note: str
    created_at: datetime


class FailedRefundOut(BaseModel):
    payment_id: uuid.UUID
    order_id: uuid.UUID
    order_ref: str
    event_id: uuid.UUID
    event_title: str
    buyer_name: str
    amount_paise: int
    failed_at: datetime | None
    attempts: int


class FailedEmailOut(BaseModel):
    id: uuid.UUID
    kind: str
    attempts: int
    last_error: str | None
    created_at: datetime


class AttentionOut(BaseModel):
    payment_reviews: list[ReviewOut]
    failed_refunds: list[FailedRefundOut]
    failed_emails: list[FailedEmailOut]


@router.get("/attention")
async def needs_attention(user: Admin, db: Db) -> AttentionOut:
    reviews = await payment_reports.payments_needing_review(db)
    failed = await payment_reports.failed_refunds(db)
    emails = await notify_reports.failed_emails(db)
    titles = await event_reports.event_titles(
        db, {r.event_id for r in reviews} | {f.event_id for f in failed}
    )
    buyers = await booking_reports.order_buyers(db, {f.order_id for f in failed})
    names = await identity.names_for(db, set(buyers.values()))
    return AttentionOut(
        payment_reviews=[
            ReviewOut(
                payment_id=r.payment_id,
                razorpay_payment_id=r.razorpay_payment_id,
                order_id=r.order_id,
                order_ref=order_ref(r.order_id),
                event_id=r.event_id,
                event_title=titles.get(r.event_id, ""),
                amount_paise=r.amount_paise,
                currency=r.currency,
                review_note=r.review_note,
                created_at=r.created_at,
            )
            for r in reviews
        ],
        failed_refunds=[
            FailedRefundOut(
                payment_id=f.payment_id,
                order_id=f.order_id,
                order_ref=order_ref(f.order_id),
                event_id=f.event_id,
                event_title=titles.get(f.event_id, ""),
                buyer_name=names.get(buyers[f.order_id], "") if f.order_id in buyers else "",
                amount_paise=f.amount_paise,
                failed_at=f.failed_at,
                attempts=f.attempts,
            )
            for f in failed
        ],
        failed_emails=[
            FailedEmailOut(
                id=e.id,
                kind=e.kind.value,
                attempts=e.attempts,
                last_error=e.last_error,
                created_at=e.created_at,
            )
            for e in emails
        ],
    )
