"""Public FastAPI dependencies of the identity module.

@router.get("/organiser/events")
async def list_events(user: Annotated[User, Depends(require_role(Role.ORGANISER))]): ...

@router.get("/orders")
async def my_orders(user: CurrentUser): ...
"""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.identity import service
from app.modules.identity.models import Role, User

SESSION_COOKIE = "pravesh_session"

DbSession = Annotated[AsyncSession, Depends(get_session)]


async def current_user(
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    """The logged-in user. 401 if there is no session cookie, or the session has expired,
    was logged out, or belongs to a deactivated account."""
    user = await service.user_for_token(db, token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "You need to log in.")
    return user


CurrentUser = Annotated[User, Depends(current_user)]


async def optional_user(
    db: DbSession,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User | None:
    """The logged-in user, or None for visitors (for public pages that show a little more
    to some people, e.g. an organiser previewing their own draft). Never raises."""
    return await service.user_for_token(db, token) if token else None


OptionalUser = Annotated[User | None, Depends(optional_user)]


def require_role(*roles: Role) -> Callable[[User], Awaitable[User]]:
    """A dependency that allows only the listed roles (403 otherwise). Roles are not
    hierarchical: list every role that should pass, e.g. require_role(ORGANISER, ADMIN)."""
    allowed = frozenset(roles)

    async def check(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You don't have access to this.")
        return user

    return check
