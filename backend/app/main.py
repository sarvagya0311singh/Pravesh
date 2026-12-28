"""FastAPI entry point. Run with: uv run uvicorn app.main:app --reload"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import health, media, site
from app.core.config import get_settings
from app.core.db import engine
from app.core.embedded_worker import start_embedded, stop_embedded
from app.core.errors import install_error_handlers
from app.core.origin_check import OriginCheckMiddleware
from app.core.redis import redis_client
from app.core.storage import MEDIA_URL_PREFIX
from app.modules.admin.router import router as admin_router
from app.modules.booking import gate
from app.modules.booking.router import router as booking_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.events.public_router import router as public_events_router
from app.modules.events.router import router as events_router
from app.modules.events.staff_router import accept_router as staff_accept_router
from app.modules.events.staff_router import router as staff_router
from app.modules.identity.router import auth_router, me_router
from app.modules.payments import fake_razorpay
from app.modules.payments.router import WEBHOOK_PATH
from app.modules.payments.router import router as payments_router
from app.modules.tickets.checkin_router import router as checkin_router
from app.modules.tickets.router import router as tickets_router


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Render's free plan: the ARQ worker runs inside this process (D-084, D-085).
    embedded = get_settings().embedded_worker
    if embedded:
        await start_embedded()
    try:
        yield
    finally:
        if embedded:
            await stop_embedded()
    await redis_client.aclose()
    await gate.close()
    await engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=f"{settings.app_name} API", lifespan=lifespan)
    # Middleware added last runs first: CORS answers preflights, then the Origin check
    # rejects state-changing requests from other sites (D-020).
    # The Razorpay webhook comes from Razorpay's servers, not a browser: it is checked by its
    # signature instead (D-041).
    app.add_middleware(
        OriginCheckMiddleware,
        allowed_origins=settings.cors_origin_list,
        exempt_paths=[WEBHOOK_PATH],
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(site.router)
    app.include_router(auth_router)
    app.include_router(me_router)
    app.include_router(events_router)
    app.include_router(public_events_router)
    app.include_router(booking_router)
    app.include_router(payments_router)
    app.include_router(staff_router)
    app.include_router(staff_accept_router)
    app.include_router(tickets_router)
    app.include_router(checkin_router)
    app.include_router(dashboard_router)
    app.include_router(admin_router)
    if settings.app_env == "test":
        # End-to-end tests only (D-069): fake Razorpay Checkout. Never mounted otherwise.
        app.include_router(fake_razorpay.router)
    install_error_handlers(app)

    if settings.storage_backend == "database":
        # Covers stored in Postgres (Render's free plan, D-085).
        app.include_router(media.router)
    elif settings.storage_backend == "local":
        # Uploaded covers from the media folder. In production Caddy serves /media itself,
        # straight from the same volume (deploy/Caddyfile), so these requests never get here.
        settings.media_root.mkdir(parents=True, exist_ok=True)
        app.mount(MEDIA_URL_PREFIX, StaticFiles(directory=settings.media_root), name="media")
    return app


app = create_app()
