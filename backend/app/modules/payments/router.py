"""Payments API (Milestone 6).

- POST /api/orders/{id}/pay: Checkout options for the buyer's hold (login; Origin check).
- POST /api/payments/verify: after Checkout succeeds (login; Origin check).
- POST /api/payments/webhook: called by Razorpay's servers. No session and no Origin check
  (exempt in main.py); it is authenticated by its signature instead.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.modules.events.timeutil import now_utc
from app.modules.identity import CurrentUser
from app.modules.payments import service
from app.modules.payments.schemas import PayOut, VerifyIn, VerifyOut

router = APIRouter(prefix="/api", tags=["payments"])

Db = Annotated[AsyncSession, Depends(get_session)]
WEBHOOK_PATH = "/api/payments/webhook"


@router.post("/orders/{order_id}/pay")
async def pay(order_id: uuid.UUID, user: CurrentUser, db: Db) -> PayOut:
    return await service.start_payment(
        db, user_id=user.id, name=user.name, email=user.email, order_id=order_id, now=now_utc()
    )


@router.post("/payments/verify")
async def verify(body: VerifyIn, user: CurrentUser, db: Db) -> VerifyOut:
    return await service.verify(db, user.id, body, now=now_utc())


@router.post(WEBHOOK_PATH.removeprefix("/api"))
async def webhook(
    request: Request,
    db: Db,
    signature: Annotated[str | None, Header(alias="X-Razorpay-Signature")] = None,
    event_id: Annotated[str | None, Header(alias="x-razorpay-event-id")] = None,
) -> dict[str, str]:
    raw = await request.body()  # the exact bytes Razorpay signed
    outcome = await service.handle_webhook(db, raw, signature, event_id, now=now_utc())
    return {"status": outcome.value}
