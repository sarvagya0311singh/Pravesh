"""Identity's public functions for the admin page (Milestone 9, D-063): find users, and
suspend or reactivate them. Suspending deletes every session of the account (logged out
everywhere) and login already refuses inactive accounts."""

import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ConflictError, NotFoundError
from app.modules.identity.contacts import _like
from app.modules.identity.models import Role, Session, User

SEARCH_LIMIT = 50
LAST_ADMIN = (
    "This is the last active admin, so it can't be suspended. Make another admin first "
    "(make create-admin)."
)


@dataclass(frozen=True)
class AdminUser:
    id: uuid.UUID
    name: str
    email: str
    role: Role
    is_active: bool
    created_at: datetime


def _admin_user(user: User) -> AdminUser:
    return AdminUser(
        id=user.id,
        name=user.name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        created_at=user.created_at,
    )


async def search_users(db: AsyncSession, text: str) -> list[AdminUser]:
    """Users whose name or email contains `text` (any case), newest first, at most 50."""
    stmt = select(User).order_by(User.created_at.desc(), User.id).limit(SEARCH_LIMIT)
    if text.strip():
        pattern = _like(text.strip())
        stmt = stmt.where(
            or_(User.name.ilike(pattern, escape="\\"), User.email.ilike(pattern, escape="\\"))
        )
    return [_admin_user(u) for u in await db.scalars(stmt)]


async def set_active(
    db: AsyncSession, user_id: uuid.UUID, *, active: bool, by: uuid.UUID
) -> AdminUser:
    """Suspend (active=False) or reactivate an account. Suspending logs it out everywhere.
    Admins can't suspend themselves (they'd lock the door behind them), and the last active
    admin can never be suspended (D-065)."""
    if not active and user_id == by:
        raise ConflictError("You can't suspend your own account.")
    if not active:
        # Lock every active admin first (in id order), so two admins suspending each other
        # at the same moment are decided one after the other (D-065).
        admins = list(
            await db.scalars(
                select(User.id)
                .where(User.role == Role.ADMIN, User.is_active.is_(True))
                .order_by(User.id)
                .with_for_update()
            )
        )
        if admins == [user_id]:
            raise ConflictError(LAST_ADMIN)
    user = await db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None:
        raise NotFoundError("User not found.")
    user.is_active = active
    if not active:
        await db.execute(delete(Session).where(Session.user_id == user_id))
    await db.commit()
    await db.refresh(user)
    return _admin_user(user)
