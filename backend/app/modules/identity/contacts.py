"""Who to email (for the notify module). Imports nothing but identity's models, so notify can
use it without an import cycle."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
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
