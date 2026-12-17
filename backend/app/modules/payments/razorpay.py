"""The only place that talks to Razorpay (D-045): async httpx, Basic auth with the key id and
secret, a 10-second timeout. Tests replace Razorpay's HTTP API with respx, so everything here
runs for real in tests except the network.

Also holds the two signature checks (Razorpay's documented HMAC-SHA256 schemes), compared in
constant time. Secrets and card details are never logged: only ids and status codes.
"""

import hashlib
import hmac
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.core.errors import UnavailableError, UpstreamError
from app.modules.payments import fake_razorpay

logger = logging.getLogger(__name__)

API_BASE = "https://api.razorpay.com/v1"
TIMEOUT_SECONDS = 10.0

NOT_SET_UP = "Payments aren't set up yet."
UNREACHABLE = "We couldn't reach the payment service. Please try again in a moment."


class PaymentsNotSetUp(UnavailableError):
    def __init__(self) -> None:
        super().__init__(NOT_SET_UP, extra={"code": "payments_not_configured"})


@dataclass(frozen=True)
class RazorpayPayment:
    """The fields of a Razorpay payment entity that we use."""

    id: str
    order_id: str | None
    amount: int
    currency: str
    status: str  # created | authorized | captured | refunded | failed
    method: str | None
    error_code: str | None
    error_description: str | None

    @classmethod
    def from_entity(cls, entity: dict[str, Any]) -> RazorpayPayment:
        return cls(
            id=str(entity["id"]),
            order_id=entity.get("order_id"),
            amount=int(entity["amount"]),
            currency=str(entity.get("currency") or ""),
            status=str(entity.get("status") or "created"),
            method=entity.get("method"),
            error_code=entity.get("error_code"),
            error_description=entity.get("error_description"),
        )


def _credentials() -> tuple[str, str]:
    settings = get_settings()
    if not settings.razorpay_enabled:
        raise PaymentsNotSetUp
    return settings.razorpay_key_id, settings.razorpay_key_secret


async def _call(
    method: str,
    path: str,
    *,
    json: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> dict[str, Any]:
    key_id, key_secret = _credentials()
    try:
        async with httpx.AsyncClient(
            base_url=API_BASE,
            auth=(key_id, key_secret),
            timeout=TIMEOUT_SECONDS,
            transport=fake_razorpay.transport(),  # None (the real API) unless APP_ENV=test
        ) as client:
            resp = await client.request(method, path, json=json, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("razorpay %s %s failed: %s", method, path, type(exc).__name__)
        raise UpstreamError(UNREACHABLE) from None
    if resp.is_error:
        # Razorpay's error body has a code and description, never our secrets.
        logger.warning("razorpay %s %s answered %s", method, path, resp.status_code)
        raise UpstreamError(UNREACHABLE)
    data: dict[str, Any] = resp.json()
    return data


async def create_order(*, amount_paise: int, receipt: str, notes: dict[str, str]) -> str:
    """Create a Razorpay order and return its id (order_...)."""
    data = await _call(
        "POST",
        "/orders",
        json={"amount": amount_paise, "currency": "INR", "receipt": receipt, "notes": notes},
    )
    return str(data["id"])


async def fetch_payment(payment_id: str) -> RazorpayPayment:
    return RazorpayPayment.from_entity(await _call("GET", f"/payments/{payment_id}"))


async def fetch_order_payments(razorpay_order_id: str) -> list[RazorpayPayment]:
    data = await _call("GET", f"/orders/{razorpay_order_id}/payments")
    return [RazorpayPayment.from_entity(item) for item in data.get("items", [])]


@dataclass(frozen=True)
class RazorpayRefund:
    id: str  # rfnd_...
    status: str  # pending | processed | failed


async def refund_in_full(
    payment_id: str, *, idempotency_key: str, notes: dict[str, str]
) -> RazorpayRefund:
    """Refund the whole payment (no amount = full). The idempotency header makes a retried
    job safe: Razorpay creates the refund only once for the same key and the same body.
    (A refund that already failed is not run again under its old key: a retry needs a new
    key, see `service.refund_key`.)"""
    data = await _call(
        "POST",
        f"/payments/{payment_id}/refund",
        json={"notes": notes},
        headers={"X-Refund-Idempotency": idempotency_key},
    )
    return RazorpayRefund(id=str(data["id"]), status=str(data.get("status") or "pending"))


# --- Signatures ---------------------------------------------------------------------------


def _hmac_matches(secret: str, message: bytes, signature: str | None) -> bool:
    if not signature:
        return False
    expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), signature.strip().lower().encode())


def webhook_signature_ok(raw_body: bytes, signature: str | None) -> bool:
    """X-Razorpay-Signature = hex HMAC-SHA256 of the raw body with the webhook secret."""
    secret = get_settings().razorpay_webhook_secret
    if not secret:
        raise PaymentsNotSetUp
    return _hmac_matches(secret, raw_body, signature)


def checkout_signature_ok(razorpay_order_id: str, payment_id: str, signature: str) -> bool:
    """Checkout's razorpay_signature = hex HMAC-SHA256 of "<order id>|<payment id>" with the
    key secret. The order id must be the one WE stored, not one sent by the browser."""
    _, key_secret = _credentials()
    return _hmac_matches(key_secret, f"{razorpay_order_id}|{payment_id}".encode(), signature)
