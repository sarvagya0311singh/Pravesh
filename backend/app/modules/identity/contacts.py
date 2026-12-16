"""Who to email (for the notify module). Imports nothing but identity's models, so notify can
use it without an import cycle."""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.identity.models import User


@dataclass(frozen=True)
class Contact:
    email: str
    name: str


async def contact_for(db: AsyncSession, user_id: uuid.UUID) -> Contact | None:
    """The address and name to email, or None if the account is gone or deactivated."""
    row = (
        await db.execute(
            select(User.email, User.name).where(User.id == user_id, User.is_active.is_(True))
        )
    ).first()
    return Contact(email=row[0], name=row[1]) if row else None


async def names_for(db: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, str]:
    """Display names by user id (deactivated accounts included), for showing who did what,
    e.g. which staff member checked a ticket in. Never emails or anything else."""
    wanted = set(user_ids)
    if not wanted:
        return {}
    rows = await db.execute(select(User.id, User.name).where(User.id.in_(wanted)))
    return {user_id: name for user_id, name in rows}


async def emails_for(db: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, Contact]:
    """Name and email by user id, for an organiser's own staff list."""
    wanted = set(user_ids)
    if not wanted:
        return {}
    rows = await db.execute(select(User.id, User.email, User.name).where(User.id.in_(wanted)))
    return {user_id: Contact(email=email, name=name) for user_id, email, name in rows}


def _like(text: str) -> str:
    """`text` as a case-insensitive "contains" pattern, with LIKE's wildcards escaped."""
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def user_ids_matching(text: str) -> Select[uuid.UUID]:
    """A subquery of the ids of users whose name or email contains `text` (any case), for
    other modules' searches (an organiser searching attendees). Returns SQL, not rows, so the
    caller's search stays one query."""
    pattern = _like(text.strip())
    return select(User.id).where(
        or_(User.name.ilike(pattern, escape="\\"), User.email.ilike(pattern, escape="\\"))
    )
