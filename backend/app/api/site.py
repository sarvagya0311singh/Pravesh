"""GET /api/site: public settings the frontend reads at runtime (not at build time), so one
build works for the demo site and any other (D-077)."""

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.core.config import get_settings

router = APIRouter()


class SiteOut(BaseModel):
    demo_mode: bool


@router.get("/api/site")
async def site(response: Response) -> SiteOut:
    response.headers["Cache-Control"] = "public, max-age=60"
    return SiteOut(demo_mode=get_settings().demo_mode)
