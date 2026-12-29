"""Health check: confirms the API can reach Postgres and Redis.

In production the public answer is only {"status": "ok"} (or "error" with a 503): which part
is down is shown only to local requests (the container's own healthcheck) and to admins
(D-070). In development and tests the details are always there (the /health page uses them).
"""

import asyncio
import ipaddress
from typing import Annotated, Literal

from fastapi import APIRouter, Cookie, Request, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app.core.config import get_settings
from app.core.db import SessionLocal, engine
from app.core.redis import redis_client
from app.modules.identity import service as identity_service
from app.modules.identity.dependencies import SESSION_COOKIE
from app.modules.identity.models import Role

router = APIRouter()

CHECK_TIMEOUT_SECONDS = 2.0

PartStatus = Literal["ok", "error"]


class HealthResponse(BaseModel):
    status: PartStatus
    db: PartStatus | None = None
    redis: PartStatus | None = None


async def check_db() -> PartStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS), engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
    except Exception:
        return "error"
    return "ok"


async def check_redis() -> PartStatus:
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS):
            await redis_client.ping()
    except Exception:
        return "error"
    return "ok"


def _is_local(request: Request) -> bool:
    """A request made on the server itself, not through the proxy (Caddy always adds
    X-Forwarded-For, so a forwarded request never counts as local, whatever it claims)."""
    if "x-forwarded-for" in request.headers or request.client is None:
        return False
    try:
        return ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        return False


async def _is_admin(token: str | None) -> bool:
    if not token:
        return False
    try:
        async with asyncio.timeout(CHECK_TIMEOUT_SECONDS), SessionLocal() as db:
            user = await identity_service.user_for_token(db, token)
    except Exception:
        return False
    return user is not None and user.role == Role.ADMIN


@router.get("/api/health", response_model=HealthResponse, response_model_exclude_none=True)
async def health(
    request: Request,
    response: Response,
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> HealthResponse:
    db, redis = await asyncio.gather(check_db(), check_redis())
    overall: PartStatus = "ok" if db == "ok" and redis == "ok" else "error"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    detailed = (
        get_settings().app_env != "production"
        or _is_local(request)
        or (db == "ok" and await _is_admin(token))
    )
    if not detailed:
        return HealthResponse(status=overall)
    return HealthResponse(status=overall, db=db, redis=redis)


class LiveResponse(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/api/live", response_model=LiveResponse)
async def live() -> LiveResponse:
    """Render's health check (Milestone 14, D-085): the process is up and answering. It
    touches neither Postgres nor Redis, so a brief Redis restart doesn't make Render restart
    the app, and health checks never keep the Neon database awake."""
    return LiveResponse()
