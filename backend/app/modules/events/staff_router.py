"""Check-in staff API (Milestone 8, D-054).

- /api/organiser/events/{id}/staff: the event's organiser lists, invites and removes staff
  (admins may look, like the rest of the event, but only the organiser changes it).
- POST /api/staff/accept: the invited person, logged in with the invited address.
"""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, BeforeValidator, EmailStr, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import ratelimit
from app.core.db import get_session
from app.modules import notify
from app.modules.events import service, staff
from app.modules.events.models import StaffInvite
from app.modules.events.timeutil import now_utc
from app.modules.identity import CurrentUser, Role, User, require_role

router = APIRouter(prefix="/api/organiser/events/{event_id}/staff", tags=["check-in staff"])
accept_router = APIRouter(prefix="/api/staff", tags=["check-in staff"])

Organiser = Annotated[User, Depends(require_role(Role.ORGANISER, Role.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_session)]

INVITES_PER_HOUR = 20  # per organiser: enough for a door team, not for spamming addresses


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


class InviteIn(BaseModel):
    email: Annotated[EmailStr, BeforeValidator(_strip), Field(max_length=254)]


class StaffOut(BaseModel):
    user_id: uuid.UUID
    name: str
    email: str
    added_at: datetime


class InviteOut(BaseModel):
    id: uuid.UUID
    email: str
    created_at: datetime
    expires_at: datetime
    expired: bool


class StaffListOut(BaseModel):
    staff: list[StaffOut]
    invites: list[InviteOut]


class AcceptIn(BaseModel):
    token: Annotated[str, Field(min_length=10, max_length=200)]


class AcceptedOut(BaseModel):
    event_id: uuid.UUID
    event_title: str


def _actor(user: User) -> service.Actor:
    return service.Actor(id=user.id, is_admin=user.role == Role.ADMIN)


def _invite_out(invite: StaffInvite, now: datetime) -> InviteOut:
    return InviteOut(
        id=invite.id,
        email=invite.email,
        created_at=invite.created_at,
        expires_at=invite.expires_at,
        expired=invite.expires_at <= now,
    )


@router.get("")
async def list_staff(event_id: uuid.UUID, user: Organiser, db: Db) -> StaffListOut:
    event = await service.get_event(db, event_id, _actor(user))
    members, invites = await staff.list_staff(db, event)
    now = now_utc()
    return StaffListOut(
        staff=[StaffOut(**m.__dict__) for m in members],
        invites=[_invite_out(i, now) for i in invites],
    )


@router.post("/invites", status_code=status.HTTP_201_CREATED)
async def invite_staff(event_id: uuid.UUID, body: InviteIn, user: Organiser, db: Db) -> InviteOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    key = f"staff-invite:{user.id}"
    if await ratelimit.hit(key, 3600) > INVITES_PER_HOUR:
        seconds = await ratelimit.retry_after(key)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"You've sent a lot of invites. Try again in {max(1, -(-seconds // 60))} minutes.",
            headers={"Retry-After": str(seconds)},
        )
    now = now_utc()
    invite = await staff.invite_staff(
        db,
        event,
        email=str(body.email),
        inviter_id=user.id,
        inviter_email=user.email,
        organiser_name=user.organiser_name or user.name,
        now=now,
    )
    await notify.send_soon(db)
    return _invite_out(invite, now)


@router.delete("/invites/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_invite(event_id: uuid.UUID, invite_id: uuid.UUID, user: Organiser, db: Db) -> None:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    await staff.cancel_invite(db, event, invite_id)


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_staff(event_id: uuid.UUID, user_id: uuid.UUID, user: Organiser, db: Db) -> None:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    await staff.remove_staff(db, event, user_id)


@accept_router.post("/accept")
async def accept_invite(body: AcceptIn, user: CurrentUser, db: Db) -> AcceptedOut:
    accepted = await staff.accept_invite(
        db, body.token, user_id=user.id, user_email=user.email, now=now_utc()
    )
    return AcceptedOut(event_id=accepted.event_id, event_title=accepted.event_title)
