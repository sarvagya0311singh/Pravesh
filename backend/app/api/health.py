"""Health check: confirms the API can reach Postgres and Redis."""

import asyncio
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from sqlalchemy import text

from app.core.db import engine
from app.core.redis import redis_client

router = APIRouter()

CHECK_TIMEOUT_SECONDS = 2.0

PartStatus = Literal["ok", "error"]


class HealthResponse(BaseModel):
    status: PartStatus
    db: PartStatus
    redis: PartStatus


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


@router.get("/api/health", response_model=HealthResponse)
async def health(response: Response) -> HealthResponse:
    db, redis = await asyncio.gather(check_db(), check_redis())
    overall: PartStatus = "ok" if db == "ok" and redis == "ok" else "error"
    if overall != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(status=overall, db=db, redis=redis)
