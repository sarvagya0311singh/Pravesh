"""Booking (Milestone 5): holds, the no-overselling guarantee, idempotency, expiry, promos.

The concurrency tests run real transactions side by side: every simulated buyer has their
own database session, and asyncio.gather starts them together, so the conditional UPDATE
on ticket_tiers is what decides who gets a seat (D-035).
"""

import asyncio
import random
import uuid
from collections import Counter
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from app.core.db import SessionLocal
from app.core.errors import ConflictError, DomainError, FieldError, NotFoundError, RuleError
from app.modules.booking import service
from app.modules.booking.models import Order, OrderItem, OrderStatus
from app.modules.booking.schemas import CheckoutIn
from app.modules.booking.service import SoldOutError
from app.modules.events.models import (
    Category,
    Event,
    EventStatus,
    PromoCode,
    PromoKind,
    TicketTier,
)
from app.modules.identity.models import User
from tests.conftest import ClientFactory

NOW = datetime.now(UTC)


# --- Helpers ------------------------------------------------------------------------------


async def make_users(n: int) -> list[uuid.UUID]:
    """Buyers written straight to the database (no password hashing: fast)."""
    async with SessionLocal() as db:
        users = [
            User(email=f"b{uuid.uuid4().hex[:10]}@example.com", name="Buyer") for _ in range(n)
        ]
        db.add_all(users)
        await db.commit()
        return [u.id for u in users]


async def make_event(
    *,
    tiers: list[dict[str, Any]],
    status: EventStatus = EventStatus.PUBLISHED,
    starts_in: timedelta = timedelta(days=10),
) -> tuple[Event, list[TicketTier]]:
    (organiser,) = await make_users(1)
    start = NOW + starts_in
    event = Event(
        organiser_id=organiser,
        slug=f"ev-{uuid.uuid4().hex[:10]}",
        title="Stand-up Night",
        category=Category.COMEDY,
        venue_name="The Chuckle Cellar",
        city="Mumbai",
        starts_at=start,
        ends_at=start + timedelta(hours=2),
        capacity=100_000,
        status=status,
        tiers=[
            TicketTier(sort_order=i, **{"name": f"Tier {i}", "price_paise": 49900, **t})
            for i, t in enumerate(tiers)
        ],
    )
    async with SessionLocal() as db:
        db.add(event)
        await db.commit()
        await db.refresh(event, ["tiers"])
    return event, sorted(event.tiers, key=lambda t: t.sort_order)


async def make_promo(event: Event, **fields: Any) -> PromoCode:
    promo = PromoCode(
        event_id=event.id, **{"code": "SAVE10", "kind": PromoKind.PERCENT, "value": 10, **fields}
    )
    async with SessionLocal() as db:
        db.add(promo)
        await db.commit()
    return promo


def body(event: Event, items: list[tuple[TicketTier, int]], promo: str | None = None) -> CheckoutIn:
    return CheckoutIn.model_validate(
        {
            "event_slug": event.slug,
            "items": [{"tier_id": str(t.id), "quantity": q} for t, q in items],
            "promo_code": promo,
        }
    )


async def hold(
    user_id: uuid.UUID,
    request: CheckoutIn,
    *,
    key: str | None = None,
    now: datetime | None = None,
) -> Order:
    """One buyer's checkout, in its own database session (as a real request would be)."""
    async with SessionLocal() as db:
        return await service.create_hold(
            db, user_id, request, idempotency_key=key or uuid.uuid4().hex, now=now or NOW
        )


async def tier_counts(tier: TicketTier) -> tuple[int, int]:
    async with SessionLocal() as db:
        row = (
            await db.execute(
                select(TicketTier.reserved_count, TicketTier.sold_count).where(
                    TicketTier.id == tier.id
                )
            )
        ).one()
    return row[0], row[1]


async def promo_used(promo: PromoCode) -> int:
    async with SessionLocal() as db:
        used = await db.scalar(select(PromoCode.used_count).where(PromoCode.id == promo.id))
    return used or 0


async def pending_quantity(tier: TicketTier) -> int:
    """Seats held by pending orders, counted from the order items themselves."""
    async with SessionLocal() as db:
        total = await db.scalar(
            select(func.coalesce(func.sum(OrderItem.quantity), 0))
            .join(Order, Order.id == OrderItem.order_id)
            .where(OrderItem.tier_id == tier.id, Order.status == OrderStatus.PENDING_PAYMENT)
        )
    return int(total or 0)


async def expire(order: Order) -> None:
    """Move a hold's expiry into the past (instead of waiting 10 minutes)."""
    async with SessionLocal() as db:
        await db.execute(
            update(Order)
            .where(Order.id == order.id)
            .values(hold_expires_at=NOW - timedelta(seconds=1))
        )
        await db.commit()


async def status_of(order: Order) -> OrderStatus:
    async with SessionLocal() as db:
        status = await db.scalar(select(Order.status).where(Order.id == order.id))
    assert status is not None
    return status


# --- No overselling (D-035) ---------------------------------------------------------------


async def test_fifty_buyers_race_for_ten_seats() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    buyers = await make_users(50)

    results = await asyncio.gather(
        *(hold(b, body(event, [(tier, 1)])) for b in buyers), return_exceptions=True
    )

    won = [r for r in results if isinstance(r, Order)]
    lost = [r for r in results if not isinstance(r, Order)]
    assert len(won) == 10
    assert len(lost) == 40 and all(isinstance(e, SoldOutError) for e in lost), {
        type(e).__name__ for e in lost
    }
    assert await tier_counts(tier) == (10, 0)
    assert await pending_quantity(tier) == 10
    assert len({o.user_id for o in won}) == 10


async def test_mixed_quantities_across_two_tiers_never_oversell() -> None:
    event, (small, large) = await make_event(tiers=[{"quantity": 7}, {"quantity": 13}])
    buyers = await make_users(40)
    rng = random.Random(2026)
    requests = []
    for _ in buyers:
        total = rng.randint(1, 4)
        first = rng.randint(0, total)
        items = [(t, q) for t, q in ((small, first), (large, total - first)) if q > 0]
        requests.append(body(event, items))

    results = await asyncio.gather(
        *(hold(b, r) for b, r in zip(buyers, requests, strict=True)), return_exceptions=True
    )

    errors = [r for r in results if not isinstance(r, Order)]
    assert all(isinstance(e, SoldOutError) for e in errors), {type(e).__name__ for e in errors}
    held: Counter[uuid.UUID] = Counter()
    for order in (r for r in results if isinstance(r, Order)):
        for item in order.items:
            assert item.tier_id is not None
            held[item.tier_id] += item.quantity
    for tier in (small, large):
        reserved, _ = await tier_counts(tier)
        assert reserved == held[tier.id] == await pending_quantity(tier)
        assert reserved <= tier.quantity
    # Demand (about 100 tickets) is far above supply (20), so both tiers sell out or very
    # nearly: a failed order never holds any seats.
    assert held[small.id] + held[large.id] >= 17


async def test_same_buyer_two_holds_at_once_only_one_wins() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 50}])
    (buyer,) = await make_users(1)

    results = await asyncio.gather(
        hold(buyer, body(event, [(tier, 2)])),
        hold(buyer, body(event, [(tier, 1)])),
        return_exceptions=True,
    )

    won = [r for r in results if isinstance(r, Order)]
    lost = [r for r in results if not isinstance(r, Order)]
    assert len(won) == 1 and len(lost) == 1
    assert isinstance(lost[0], ConflictError)
    assert "already have tickets on hold" in lost[0].message
    reserved, _ = await tier_counts(tier)
    assert reserved == won[0].items[0].quantity


# --- Idempotency (D-036) ------------------------------------------------------------------


async def test_same_key_returns_the_same_order_and_reserves_once() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    request = body(event, [(tier, 2)])

    first = await hold(buyer, request, key="key-1")
    again = await hold(buyer, request, key="key-1")
    assert again.id == first.id
    assert await tier_counts(tier) == (2, 0)

    with pytest.raises(ConflictError, match="different"):
        await hold(buyer, body(event, [(tier, 3)]), key="key-1")
    assert await tier_counts(tier) == (2, 0)


async def test_same_key_sent_twice_at_once_makes_one_order() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    request = body(event, [(tier, 2)])

    results = await asyncio.gather(
        hold(buyer, request, key="double-click"),
        hold(buyer, request, key="double-click"),
        return_exceptions=True,
    )

    orders = [r for r in results if isinstance(r, Order)]
    assert len(orders) == 2, results  # both callers get the order back
    assert orders[0].id == orders[1].id
    assert await tier_counts(tier) == (2, 0)


async def test_keys_are_per_user() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    a, b = await make_users(2)
    first = await hold(a, body(event, [(tier, 1)]), key="same")
    second = await hold(b, body(event, [(tier, 1)]), key="same")
    assert first.id != second.id


# --- Expiry and release (D-035) -----------------------------------------------------------


async def test_cron_releases_expired_holds_once() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    promo = await make_promo(event, max_uses=5)
    a, b = await make_users(2)
    expired = await hold(a, body(event, [(tier, 3)], promo="SAVE10"))
    live = await hold(b, body(event, [(tier, 2)]))
    assert await tier_counts(tier) == (5, 0)
    assert await promo_used(promo) == 1

    await expire(expired)
    async with SessionLocal() as db:
        assert await service.release_expired(db, now=NOW) == 1
    assert await status_of(expired) == OrderStatus.EXPIRED
    assert await status_of(live) == OrderStatus.PENDING_PAYMENT
    assert await tier_counts(tier) == (2, 0)
    assert await promo_used(promo) == 0

    async with SessionLocal() as db:  # running again changes nothing
        assert await service.release_expired(db, now=NOW) == 0
    assert await tier_counts(tier) == (2, 0)
    assert await promo_used(promo) == 0


async def test_releases_running_at_the_same_time_release_each_hold_once() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 20}])
    buyers = await make_users(8)
    orders = [await hold(b, body(event, [(tier, 2)])) for b in buyers]
    for order in orders:
        await expire(order)

    async def run() -> int:
        async with SessionLocal() as db:
            return await service.release_expired(db, now=NOW)

    released = await asyncio.gather(run(), run(), run())
    assert sum(released) == 8
    assert await tier_counts(tier) == (0, 0)


async def test_checkout_releases_expired_holds_inline_before_saying_sold_out() -> None:
    """The worker may be late: the last seat must still come back on time."""
    event, (tier,) = await make_event(tiers=[{"quantity": 1}])
    a, b = await make_users(2)
    first = await hold(a, body(event, [(tier, 1)]))
    with pytest.raises(SoldOutError):
        await hold(b, body(event, [(tier, 1)]))

    await expire(first)
    second = await hold(b, body(event, [(tier, 1)]))
    assert second.status == OrderStatus.PENDING_PAYMENT
    assert await status_of(first) == OrderStatus.EXPIRED
    assert await tier_counts(tier) == (1, 0)


async def test_own_expired_hold_does_not_block_a_new_one() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 5}])
    (buyer,) = await make_users(1)
    old = await hold(buyer, body(event, [(tier, 4)]))
    await expire(old)

    new = await hold(buyer, body(event, [(tier, 4)]))
    assert new.id != old.id
    assert await status_of(old) == OrderStatus.EXPIRED
    assert await tier_counts(tier) == (4, 0)


async def test_hold_lasts_hold_minutes() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 5}])
    (buyer,) = await make_users(1)
    order = await hold(buyer, body(event, [(tier, 1)]))
    assert order.hold_expires_at == NOW + timedelta(minutes=10)


# --- Pricing and promos (D-037) -----------------------------------------------------------


async def test_prices_come_from_the_tiers_and_are_snapshotted() -> None:
    event, (general, vip) = await make_event(
        tiers=[{"quantity": 10, "price_paise": 49900}, {"quantity": 10, "price_paise": 199900}]
    )
    (buyer,) = await make_users(1)
    order = await hold(buyer, body(event, [(general, 2), (vip, 1)]))
    assert (order.subtotal_paise, order.discount_paise, order.total_paise) == (299700, 0, 299700)
    assert order.currency == "INR"
    snapshot = {i.tier_name: (i.quantity, i.unit_price_paise) for i in order.items}
    assert snapshot == {"Tier 0": (2, 49900), "Tier 1": (1, 199900)}


async def test_percent_discount_rounds_down_to_whole_paise() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10, "price_paise": 33333}])
    await make_promo(event, code="FIFTEEN", value=15)
    (buyer,) = await make_users(1)
    order = await hold(buyer, body(event, [(tier, 3)], promo="fifteen"))
    # 15% of 99,999 paise is 14,999.85 -> 14,999.
    assert (order.subtotal_paise, order.discount_paise, order.total_paise) == (
        99999,
        14999,
        85000,
    )


async def test_discount_never_goes_below_one_rupee_per_ticket() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10, "price_paise": 49900}])
    await make_promo(event, code="BIGFLAT", kind=PromoKind.FLAT, value=500_000)
    await make_promo(event, code="FREE", kind=PromoKind.PERCENT, value=100)
    a, b = await make_users(2)
    flat = await hold(a, body(event, [(tier, 2)], promo="BIGFLAT"))
    assert (flat.discount_paise, flat.total_paise) == (99600, 200)
    full = await hold(b, body(event, [(tier, 3)], promo="FREE"))
    assert full.total_paise == 300


async def test_promo_max_uses_holds_under_concurrency() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 100}])
    promo = await make_promo(event, max_uses=3)
    buyers = await make_users(12)

    results = await asyncio.gather(
        *(hold(b, body(event, [(tier, 1)], promo="SAVE10")) for b in buyers),
        return_exceptions=True,
    )

    won = [r for r in results if isinstance(r, Order)]
    lost = [r for r in results if not isinstance(r, Order)]
    assert len(won) == 3 and all(o.discount_paise > 0 for o in won)
    assert all(isinstance(e, FieldError) and e.field == "promo_code" for e in lost)
    assert await promo_used(promo) == 3
    assert await tier_counts(tier) == (3, 0)  # failed orders hold no seats


async def test_promo_once_per_buyer_and_given_back_on_cancel() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    promo = await make_promo(event)
    (buyer,) = await make_users(1)
    first = await hold(buyer, body(event, [(tier, 1)], promo="SAVE10"))
    async with SessionLocal() as db:
        await service.cancel_order(db, buyer, first.id, now=NOW)
    assert await promo_used(promo) == 0

    # Cancelled orders don't count, so the code can be used again...
    second = await hold(buyer, body(event, [(tier, 1)], promo="SAVE10"))
    # ...but once an order with it is paid, not a second time.
    async with SessionLocal() as db:
        await db.execute(update(Order).where(Order.id == second.id).values(status=OrderStatus.PAID))
        await db.commit()
    with pytest.raises(FieldError, match="already used"):
        await hold(buyer, body(event, [(tier, 1)], promo="SAVE10"))


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"is_active": False}, "isn't active"),
        ({"valid_from": NOW + timedelta(days=1)}, "isn't valid yet"),
        ({"valid_until": NOW - timedelta(minutes=1)}, "has expired"),
    ],
)
async def test_promo_rules(fields: dict[str, Any], message: str) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    await make_promo(event, **fields)
    (buyer,) = await make_users(1)
    with pytest.raises(FieldError, match=message) as err:
        await hold(buyer, body(event, [(tier, 1)], promo="SAVE10"))
    assert err.value.field == "promo_code"
    assert await tier_counts(tier) == (0, 0)


async def test_promo_from_another_event_is_not_found() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    other, _ = await make_event(tiers=[{"quantity": 10}])
    await make_promo(other, code="OTHER")
    (buyer,) = await make_users(1)
    with pytest.raises(FieldError, match="isn't a code for this event"):
        await hold(buyer, body(event, [(tier, 1)], promo="OTHER"))


# --- Rules ---------------------------------------------------------------------------------


async def test_at_most_four_tickets_per_order() -> None:
    event, (a, b) = await make_event(tiers=[{"quantity": 10}, {"quantity": 10}])
    (buyer,) = await make_users(1)
    with pytest.raises(FieldError, match="up to 4 tickets"):
        await hold(buyer, body(event, [(a, 3), (b, 2)]))
    assert await tier_counts(a) == (0, 0)


async def test_tiers_must_belong_to_the_event_and_be_on_sale() -> None:
    event, (on_sale, later, closed) = await make_event(
        tiers=[
            {"quantity": 10},
            {"quantity": 10, "sale_starts_at": NOW + timedelta(days=1)},
            {
                "quantity": 10,
                "sale_ends_at": NOW - timedelta(days=1),
                "sale_starts_at": NOW - timedelta(days=2),
            },
        ]
    )
    _, (foreign,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)

    with pytest.raises(FieldError, match="isn't part of this event"):
        await hold(buyer, body(event, [(foreign, 1)]))
    with pytest.raises(FieldError, match="isn't on sale yet"):
        await hold(buyer, body(event, [(later, 1)]))
    with pytest.raises(FieldError, match="no longer on sale"):
        await hold(buyer, body(event, [(closed, 1)]))
    with pytest.raises(FieldError, match="once"):
        await hold(buyer, body(event, [(on_sale, 1), (on_sale, 1)]))


async def test_only_published_events_take_bookings() -> None:
    (buyer,) = await make_users(1)
    draft, (t1,) = await make_event(tiers=[{"quantity": 10}], status=EventStatus.DRAFT)
    with pytest.raises(NotFoundError):
        await hold(buyer, body(draft, [(t1, 1)]))
    cancelled, (t2,) = await make_event(tiers=[{"quantity": 10}], status=EventStatus.CANCELLED)
    with pytest.raises(RuleError, match="cancelled"):
        await hold(buyer, body(cancelled, [(t2, 1)]))
    started, (t3,) = await make_event(tiers=[{"quantity": 10}], starts_in=timedelta(minutes=-30))
    with pytest.raises(DomainError):
        await hold(buyer, body(started, [(t3, 1)]))


def test_request_shape_is_checked() -> None:
    with pytest.raises(ValueError, match="greater than or equal to 1"):
        CheckoutIn.model_validate(
            {"event_slug": "x", "items": [{"tier_id": str(uuid.uuid4()), "quantity": 0}]}
        )
    with pytest.raises(ValueError):
        CheckoutIn.model_validate({"event_slug": "x", "items": []})


# --- HTTP API -----------------------------------------------------------------------------


async def published_event_via_api(org: AsyncClient, *, quantity: int = 10) -> dict[str, Any]:
    base = "/api/organiser/events"
    day = (NOW + timedelta(days=9)).strftime("%Y-%m-%d")
    created = await org.post(
        base,
        json={
            "title": "API Show",
            "category": "comedy",
            "venue_name": "The Chuckle Cellar",
            "city": "Mumbai",
            "starts_at_local": f"{day}T20:00",
            "ends_at_local": f"{day}T22:00",
            "capacity": 500,
        },
    )
    event: dict[str, Any] = created.json()
    r = await org.post(
        f"{base}/{event['id']}/tiers",
        json={"name": "General", "price_paise": 49900, "quantity": quantity},
    )
    assert r.status_code == 201, r.text
    await org.post(
        f"{base}/{event['id']}/promo-codes",
        json={"code": "HALF", "kind": "percent", "value": 50},
    )
    published = await org.post(f"{base}/{event['id']}/publish")
    assert published.status_code == 200, published.text
    data: dict[str, Any] = published.json()
    return data


def checkout_json(event: dict[str, Any], quantity: int, promo: str | None = None) -> dict[str, Any]:
    return {
        "event_slug": event["slug"],
        "items": [{"tier_id": event["tiers"][0]["id"], "quantity": quantity}],
        "promo_code": promo,
    }


async def test_quote_shows_the_discount_without_reserving(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    event = await published_event_via_api(org)
    buyer = await make_client("buyer")

    resp = await buyer.post("/api/checkout/quote", json=checkout_json(event, 2, "half"))
    assert resp.status_code == 200, resp.text
    quote = resp.json()
    assert (quote["subtotal_paise"], quote["discount_paise"], quote["total_paise"]) == (
        99800,
        49900,
        49900,
    )
    assert quote["promo_code"] == "HALF"
    assert quote["items"][0] == {
        "tier_id": event["tiers"][0]["id"],
        "tier_name": "General",
        "quantity": 2,
        "unit_price_paise": 49900,
        "line_total_paise": 99800,
    }
    public = (await buyer.get(f"/api/events/{event['slug']}")).json()
    assert public["tiers"][0]["remaining"] == 10  # nothing reserved

    bad = await buyer.post("/api/checkout/quote", json=checkout_json(event, 1, "NOPE"))
    assert bad.status_code == 422
    assert bad.json()["detail"][0]["loc"] == ["body", "promo_code"]


async def test_hold_api_flow(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    event = await published_event_via_api(org, quantity=3)
    buyer = await make_client("buyer")
    other = await make_client("buyer")
    anon = await make_client("anon")
    url = "/api/checkout/holds"

    assert (await anon.post(url, json=checkout_json(event, 1))).status_code == 401
    missing_key = await buyer.post(url, json=checkout_json(event, 1))
    assert missing_key.status_code == 422

    resp = await buyer.post(url, json=checkout_json(event, 2), headers={"Idempotency-Key": "k1"})
    assert resp.status_code == 201, resp.text
    order = resp.json()
    assert order["status"] == "pending_payment"
    assert order["total_paise"] == 99800 and order["event"]["slug"] == event["slug"]
    assert order["hold_expires_at"] and order["server_now"]
    again = await buyer.post(url, json=checkout_json(event, 2), headers={"Idempotency-Key": "k1"})
    assert again.status_code == 200 and again.json()["id"] == order["id"]
    changed = await buyer.post(url, json=checkout_json(event, 1), headers={"Idempotency-Key": "k1"})
    assert changed.status_code == 409

    public = (await anon.get(f"/api/events/{event['slug']}")).json()
    assert public["tiers"][0]["remaining"] == 1
    assert public["tiers"][0]["low_stock"] is True

    sold_out = await other.post(url, json=checkout_json(event, 2), headers={"Idempotency-Key": "x"})
    assert sold_out.status_code == 409
    issue = sold_out.json()["detail"][0]
    assert issue["loc"] == ["body", "items", event["tiers"][0]["id"]]
    assert issue["msg"] == "Only 1 left for General."

    second_hold = await buyer.post(
        url, json=checkout_json(event, 1), headers={"Idempotency-Key": "k2"}
    )
    assert second_hold.status_code == 409
    assert second_hold.json()["order_id"] == order["id"]

    # Own orders only.
    assert (await buyer.get(f"/api/orders/{order['id']}")).status_code == 200
    assert (await other.get(f"/api/orders/{order['id']}")).status_code == 404
    assert (await other.post(f"/api/orders/{order['id']}/cancel")).status_code == 404
    listed = (await buyer.get("/api/me/orders")).json()
    assert [o["id"] for o in listed] == [order["id"]]

    cancelled = await buyer.post(f"/api/orders/{order['id']}/cancel")
    assert cancelled.status_code == 200 and cancelled.json()["status"] == "cancelled"
    assert (await buyer.post(f"/api/orders/{order['id']}/cancel")).json()["status"] == "cancelled"
    public = (await anon.get(f"/api/events/{event['slug']}")).json()
    assert public["tiers"][0]["remaining"] == 3

    # Fill it up: the tier shows as sold out.
    full = await other.post(url, json=checkout_json(event, 3), headers={"Idempotency-Key": "y"})
    assert full.status_code == 201
    public = (await anon.get(f"/api/events/{event['slug']}")).json()
    assert public["tiers"][0]["sale_state"] == "sold_out"
    assert public["tiers"][0]["remaining"] == 0
    assert public["price_from_paise"] is None


async def test_newest_orders_first_and_expired_holds_show_as_expired(
    make_client: ClientFactory,
) -> None:
    org = await make_client("organiser")
    first_event = await published_event_via_api(org)
    second_event = await published_event_via_api(org)
    buyer = await make_client("buyer")
    url = "/api/checkout/holds"
    a = (
        await buyer.post(url, json=checkout_json(first_event, 1), headers={"Idempotency-Key": "a"})
    ).json()
    b = (
        await buyer.post(url, json=checkout_json(second_event, 1), headers={"Idempotency-Key": "b"})
    ).json()
    async with SessionLocal() as db:
        await db.execute(
            update(Order)
            .where(Order.id == uuid.UUID(a["id"]))
            .values(hold_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await db.commit()

    listed = (await buyer.get("/api/me/orders")).json()
    assert [o["id"] for o in listed] == [b["id"], a["id"]]
    viewed = (await buyer.get(f"/api/orders/{a['id']}")).json()
    assert viewed["status"] == "expired"
    public = (await buyer.get(f"/api/events/{first_event['slug']}")).json()
    assert public["tiers"][0]["remaining"] == 10


# --- Organiser guardrails (D-038) ---------------------------------------------------------


async def test_organiser_guardrails_once_seats_are_reserved(make_client: ClientFactory) -> None:
    org = await make_client("organiser")
    event = await published_event_via_api(org, quantity=10)
    tier_id = event["tiers"][0]["id"]
    base = f"/api/organiser/events/{event['id']}"
    buyer = await make_client("buyer")
    held = await buyer.post(
        "/api/checkout/holds", json=checkout_json(event, 4), headers={"Idempotency-Key": "g"}
    )
    order = held.json()

    too_low = await org.patch(f"{base}/tiers/{tier_id}", json={"quantity": 3})
    assert too_low.status_code == 422
    assert too_low.json()["detail"][0]["loc"] == ["body", "quantity"]
    assert "4 tickets are already reserved" in too_low.json()["detail"][0]["msg"]
    assert (await org.patch(f"{base}/tiers/{tier_id}", json={"quantity": 4})).status_code == 200

    # A second tier so "last tier" isn't what stops the delete.
    await org.post(f"{base}/tiers", json={"name": "VIP", "price_paise": 99900, "quantity": 5})
    blocked = await org.delete(f"{base}/tiers/{tier_id}")
    assert blocked.status_code == 409
    assert "reserved" in blocked.json()["detail"]

    # A new price only affects new orders.
    await org.patch(f"{base}/tiers/{tier_id}", json={"price_paise": 99900})
    kept = (await buyer.get(f"/api/orders/{order['id']}")).json()
    assert kept["items"][0]["unit_price_paise"] == 49900 and kept["total_paise"] == 199600

    # The organiser sees the counters.
    tier = (await org.get(base)).json()["tiers"][0]
    assert (tier["reserved_count"], tier["sold_count"]) == (4, 0)

    # Cancelling the event releases its holds.
    assert (await org.post(f"{base}/cancel")).status_code == 200
    after = (await buyer.get(f"/api/orders/{order['id']}")).json()
    assert after["status"] == "cancelled"
    tier = (await org.get(base)).json()["tiers"][0]
    assert tier["reserved_count"] == 0


async def test_a_tier_whose_holds_were_released_can_be_deleted(
    make_client: ClientFactory,
) -> None:
    org = await make_client("organiser")
    event = await published_event_via_api(org, quantity=10)
    tier_id = event["tiers"][0]["id"]
    base = f"/api/organiser/events/{event['id']}"
    buyer = await make_client("buyer")
    order = (
        await buyer.post(
            "/api/checkout/holds", json=checkout_json(event, 1), headers={"Idempotency-Key": "d"}
        )
    ).json()
    await buyer.post(f"/api/orders/{order['id']}/cancel")
    await org.post(f"{base}/tiers", json={"name": "VIP", "price_paise": 99900, "quantity": 5})

    assert (await org.delete(f"{base}/tiers/{tier_id}")).status_code == 200
    kept = (await buyer.get(f"/api/orders/{order['id']}")).json()
    assert kept["items"][0]["tier_name"] == "General"  # the snapshot survives
