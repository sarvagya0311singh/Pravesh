"""A stand-in for Razorpay, used ONLY when APP_ENV=test (the end-to-end tests, D-069).

Two pieces, both off everywhere else:
- `transport()`: an httpx transport that answers the few Razorpay API calls Pravesh makes
  (create an order, fetch a payment, list an order's payments, refund) from Redis, so
  `razorpay.py` runs unchanged with no network.
- `router`: POST /api/test/razorpay/checkout does what Razorpay Checkout does when a buyer
  pays: it records a captured payment, sends a SIGNED `payment.captured` webhook through the
  real webhook handler (signature check, dedupe, apply_payment), and returns the three
  values Checkout gives the browser, signed with the key secret like Razorpay does. The
  browser's test double for checkout.js calls it.

Guards: the router is only mounted when APP_ENV=test, and also answers 404 unless APP_ENV is
test at request time; APP_ENV=test refuses to start unless the database name ends in _test or
_e2e (config.py); production pins APP_ENV=production (docker-compose.prod.yml).
"""

import hashlib
import hmac
import json
import re
import uuid
from typing import Annotated, Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.core.redis import redis_client
from app.modules.events.timeutil import now_utc

PREFIX = "e2e:rzp:"
TTL_SECONDS = 24 * 60 * 60


def enabled() -> bool:
    return get_settings().app_env == "test"


def _json(status_code: int, body: dict[str, Any]) -> httpx.Response:
    return httpx.Response(status_code, json=body)


async def _handle(request: httpx.Request) -> httpx.Response:
    path = request.url.path.removeprefix("/v1")
    if request.method == "POST" and path == "/orders":
        body = json.loads(request.content)
        order_id = f"order_E2E{uuid.uuid4().hex[:14]}"
        await redis_client.set(f"{PREFIX}order:{order_id}", int(body["amount"]), ex=TTL_SECONDS)
        return _json(
            200,
            {
                "id": order_id,
                "amount": body["amount"],
                "currency": body.get("currency", "INR"),
                "receipt": body.get("receipt"),
                "status": "created",
            },
        )
    if request.method == "GET" and (m := re.fullmatch(r"/payments/([\w]+)", path)):
        raw = await redis_client.get(f"{PREFIX}payment:{m[1]}")
        if raw is None:
            return _json(404, {"error": {"code": "BAD_REQUEST_ERROR"}})
        return _json(200, json.loads(raw))
    if request.method == "GET" and (m := re.fullmatch(r"/orders/([\w]+)/payments", path)):
        ids = await redis_client.smembers(f"{PREFIX}order-payments:{m[1]}")  # type: ignore[misc]
        items = [
            json.loads(r) for i in ids if (r := await redis_client.get(f"{PREFIX}payment:{i}"))
        ]
        return _json(200, {"count": len(items), "items": items})
    if request.method == "POST" and re.fullmatch(r"/payments/[\w]+/refund", path):
        return _json(200, {"id": f"rfnd_E2E{uuid.uuid4().hex[:14]}", "status": "processed"})
    return _json(404, {"error": {"code": "BAD_REQUEST_ERROR", "description": "not faked"}})


def transport() -> httpx.AsyncBaseTransport | None:
    """The fake Razorpay API in test mode; None (the real network) everywhere else."""
    return httpx.MockTransport(_handle) if enabled() else None


def _sign(secret: str, message: bytes) -> str:
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


# --- The test-only checkout route ---------------------------------------------------------


async def _only_in_test_mode() -> None:
    if not enabled():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")


router = APIRouter(
    prefix="/api/test", tags=["test only"], dependencies=[Depends(_only_in_test_mode)]
)


class CheckoutIn(BaseModel):
    razorpay_order_id: str


class CheckoutOut(BaseModel):
    razorpay_payment_id: str
    razorpay_order_id: str
    razorpay_signature: str


@router.post("/razorpay/checkout")
async def checkout(
    body: CheckoutIn, db: Annotated[AsyncSession, Depends(get_session)]
) -> CheckoutOut:
    """A buyer completes Razorpay Checkout for this Razorpay order."""
    from app.modules.payments import service  # here: service imports razorpay imports us

    amount = await redis_client.get(f"{PREFIX}order:{body.razorpay_order_id}")
    if amount is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown Razorpay order.")
    payment_id = f"pay_E2E{uuid.uuid4().hex[:14]}"
    entity = {
        "id": payment_id,
        "entity": "payment",
        "order_id": body.razorpay_order_id,
        "amount": int(amount),
        "currency": "INR",
        "status": "captured",
        "method": "upi",
        "error_code": None,
        "error_description": None,
    }
    await redis_client.set(f"{PREFIX}payment:{payment_id}", json.dumps(entity), ex=TTL_SECONDS)
    await redis_client.sadd(f"{PREFIX}order-payments:{body.razorpay_order_id}", payment_id)  # type: ignore[misc]

    settings = get_settings()
    raw = json.dumps(
        {"event": "payment.captured", "payload": {"payment": {"entity": entity}}}
    ).encode()
    await service.handle_webhook(
        db,
        raw,
        _sign(settings.razorpay_webhook_secret, raw),
        f"evt_E2E{uuid.uuid4().hex[:14]}",
        now=now_utc(),
    )
    signature = _sign(
        settings.razorpay_key_secret, f"{body.razorpay_order_id}|{payment_id}".encode()
    )
    return CheckoutOut(
        razorpay_payment_id=payment_id,
        razorpay_order_id=body.razorpay_order_id,
        razorpay_signature=signature,
    )
