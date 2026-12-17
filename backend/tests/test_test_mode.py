"""The end-to-end test hook (D-069): fake Razorpay and /api/test, only with APP_ENV=test."""

import uuid
from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.main import app, create_app
from app.modules.payments import fake_razorpay
from app.modules.tickets.models import Ticket
from tests.conftest import ORIGIN, PASSWORD
from tests.test_booking import make_event

CHECKOUT = "/api/test/razorpay/checkout"


def client_for(application: FastAPI) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=application),
        base_url="http://test",
        headers={"Origin": ORIGIN},
    )


@pytest.fixture
async def test_mode_app(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[FastAPI]:
    monkeypatch.setattr(get_settings(), "app_env", "test")
    yield create_app()


async def test_the_test_routes_do_not_exist_outside_test_mode() -> None:
    async with client_for(app) as client:  # development (the suite's default)
        assert (await client.post(CHECKOUT, json={"razorpay_order_id": "x"})).status_code == 404
    assert fake_razorpay.transport() is None


async def test_production_never_mounts_them(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "production")
    production = create_app()
    assert not [p for p in production.openapi()["paths"] if p.startswith("/api/test")]
    async with client_for(production) as client:
        assert (await client.post(CHECKOUT, json={"razorpay_order_id": "x"})).status_code == 404
    assert fake_razorpay.transport() is None


async def test_the_routes_refuse_if_the_environment_changes(
    test_mode_app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "app_env", "development")
    assert CHECKOUT in test_mode_app.openapi()["paths"]  # mounted, but the guard refuses
    async with client_for(test_mode_app) as client:
        resp = await client.post(CHECKOUT, json={"razorpay_order_id": "x"})
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Not Found"


async def test_a_full_payment_in_test_mode(test_mode_app: FastAPI) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    async with client_for(test_mode_app) as buyer:
        resp = await buyer.post(
            "/api/auth/register",
            json={"name": "Asha Rao", "email": "asha@example.com", "password": PASSWORD},
        )
        assert resp.status_code == 201
        resp = await buyer.post(
            "/api/checkout/holds",
            headers={"Idempotency-Key": uuid.uuid4().hex},
            json={"event_slug": event.slug, "items": [{"tier_id": str(tier.id), "quantity": 2}]},
        )
        assert resp.status_code == 201, resp.text
        order_id = resp.json()["id"]

        pay = await buyer.post(f"/api/orders/{order_id}/pay")
        assert pay.status_code == 200, pay.text
        rzp_order = pay.json()["razorpay_order_id"]
        assert rzp_order.startswith("order_E2E")

        unknown = await buyer.post(CHECKOUT, json={"razorpay_order_id": "order_nope"})
        assert unknown.json()["detail"] == "Unknown Razorpay order."

        # Checkout "succeeds": a signed webhook confirms the order on the server.
        done = await buyer.post(CHECKOUT, json={"razorpay_order_id": rzp_order})
        assert done.status_code == 200, done.text
        order = (await buyer.get(f"/api/orders/{order_id}")).json()
        assert order["status"] == "paid"

        # The browser then verifies, as after a real Checkout: the signature checks out and
        # the (fake) Razorpay API agrees; nothing is applied twice.
        verify = await buyer.post("/api/payments/verify", json=done.json())
        assert verify.status_code == 200, verify.text
        assert verify.json()["status"] == "paid"

        forged = {**done.json(), "razorpay_signature": "0" * 64}
        assert (await buyer.post("/api/payments/verify", json=forged)).status_code == 400

    async with SessionLocal() as db:
        tickets = await db.scalar(
            select(func.count()).select_from(Ticket).where(Ticket.order_id == uuid.UUID(order_id))
        )
    assert tickets == 2
