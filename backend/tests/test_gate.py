"""The Redis fast gate (D-067): sold-out answers from Redis, falling back to Postgres, giving
seats back, resync, and the no-overselling race with the gate on and off.

Counters only exist after `gate.resync` (the worker's job), so the rest of the test suite
runs with the gate effectively skipped; these tests create them on purpose.
"""

import asyncio
import uuid
from datetime import timedelta

import pytest
from redis.asyncio import Redis
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.db import SessionLocal
from app.core.errors import ConflictError, RuleError
from app.core.redis import redis_client
from app.modules.booking import gate, service
from app.modules.booking.models import Order, OrderStatus
from app.modules.booking.service import SoldOutError
from app.modules.events import inventory
from app.modules.events.models import EventStatus, TicketTier
from tests.test_booking import NOW, body, expire, hold, make_event, make_users, tier_counts


async def counter(tier: TicketTier) -> int | None:
    value = await redis_client.get(gate.key(tier.id))
    return None if value is None else int(value)


async def set_counter(tier: TicketTier, value: int) -> None:
    await redis_client.set(gate.key(tier.id), value, ex=gate.TTL_SECONDS)


async def resync() -> int:
    async with SessionLocal() as db:
        return await gate.resync(db, now=NOW)


async def orders_count() -> int:
    async with SessionLocal() as db:
        return int(await db.scalar(select(func.count()).select_from(Order)) or 0)


@pytest.fixture
def reservations(monkeypatch: pytest.MonkeyPatch) -> list[uuid.UUID]:
    """Every tier reservation that reached Postgres (the conditional UPDATE), recorded."""
    seen: list[uuid.UUID] = []
    real = inventory.reserve_seats

    async def counting(db, tier_id, quantity):  # type: ignore[no-untyped-def]
        seen.append(tier_id)
        return await real(db, tier_id, quantity)

    monkeypatch.setattr(inventory, "reserve_seats", counting)
    return seen


async def test_a_sold_out_gate_answers_without_touching_postgres(
    reservations: list[uuid.UUID],
) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await set_counter(tier, 1)  # Redis thinks one seat is left

    with pytest.raises(SoldOutError) as caught:
        await hold(buyer, body(event, [(tier, 2)]))

    assert "Only 1 left" in str(caught.value.issues)
    assert reservations == []
    assert await orders_count() == 0
    assert await tier_counts(tier) == (0, 0)
    assert await counter(tier) == 1  # a refusal takes nothing


async def test_a_passing_gate_takes_seats_and_postgres_decides(
    reservations: list[uuid.UUID],
) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await resync()

    order = await hold(buyer, body(event, [(tier, 3)]))

    assert order.status == OrderStatus.PENDING_PAYMENT
    assert reservations == [tier.id]
    assert await counter(tier) == 7
    assert await tier_counts(tier) == (3, 0)


async def test_two_tiers_are_checked_together(reservations: list[uuid.UUID]) -> None:
    event, (front, back) = await make_event(tiers=[{"quantity": 10}, {"quantity": 10}])
    (buyer,) = await make_users(1)
    await set_counter(front, 5)
    await set_counter(back, 0)

    with pytest.raises(SoldOutError):
        await hold(buyer, body(event, [(front, 2), (back, 1)]))

    assert reservations == []
    assert await counter(front) == 5  # all or nothing: the front tier wasn't taken either


async def test_redis_down_falls_back_to_postgres(
    monkeypatch: pytest.MonkeyPatch, reservations: list[uuid.UUID]
) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    dead = Redis.from_url("redis://127.0.0.1:1/0")  # nothing listens on port 1
    monkeypatch.setattr(gate, "_client", lambda: dead)

    order = await hold(buyer, body(event, [(tier, 2)]))

    assert order.status == OrderStatus.PENDING_PAYMENT
    assert reservations == [tier.id]
    await dead.aclose()


async def test_a_slow_redis_falls_back_to_postgres(monkeypatch: pytest.MonkeyPatch) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)

    class Slow:
        async def eval(self, *args: object) -> object:
            await asyncio.sleep(5)
            raise AssertionError("never reached")

    monkeypatch.setattr(gate, "_client", lambda: Slow())
    order = await asyncio.wait_for(hold(buyer, body(event, [(tier, 1)])), timeout=3)
    assert order.status == OrderStatus.PENDING_PAYMENT


async def test_a_missing_counter_falls_back_to_postgres(reservations: list[uuid.UUID]) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)

    order = await hold(buyer, body(event, [(tier, 2)]))

    assert order.status == OrderStatus.PENDING_PAYMENT
    assert reservations == [tier.id]
    assert await counter(tier) is None  # only resync creates counters


async def test_switched_off_the_gate_is_ignored(
    monkeypatch: pytest.MonkeyPatch, reservations: list[uuid.UUID]
) -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await set_counter(tier, 0)
    monkeypatch.setattr(get_settings(), "redis_gate_enabled", False)

    order = await hold(buyer, body(event, [(tier, 2)]))

    assert order.status == OrderStatus.PENDING_PAYMENT
    assert reservations == [tier.id]
    assert await resync() == 0
    assert await counter(tier) == 0


async def test_seats_go_back_when_postgres_says_sold_out() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 2}])
    first, second = await make_users(2)
    await hold(first, body(event, [(tier, 2)]))
    await set_counter(tier, 4)  # drifted upwards: Redis lets the next request through

    with pytest.raises(SoldOutError):
        await hold(second, body(event, [(tier, 1)]))

    assert await counter(tier) == 4  # given back
    assert await tier_counts(tier) == (2, 0)


async def test_seats_go_back_when_the_transaction_fails_otherwise() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await resync()
    await hold(buyer, body(event, [(tier, 1)]))
    assert await counter(tier) == 9

    with pytest.raises(ConflictError):  # one active hold per buyer per event (D-016)
        await hold(buyer, body(event, [(tier, 2)]))

    assert await counter(tier) == 9


async def test_seats_go_back_when_the_event_was_cancelled_meanwhile() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    (buyer,) = await make_users(1)
    await set_counter(tier, 10)
    async with SessionLocal() as db:
        ev = await db.get(type(event), event.id)
        assert ev is not None
        ev.status = EventStatus.CANCELLED
        await db.commit()

    with pytest.raises(RuleError, match="cancelled"):
        await hold(buyer, body(event, [(tier, 1)]))
    assert await counter(tier) == 10


async def test_every_release_gives_seats_back() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    a, b = await make_users(2)
    await resync()

    expiring = await hold(a, body(event, [(tier, 3)]))
    cancelling = await hold(b, body(event, [(tier, 2)]))
    assert await counter(tier) == 5

    await expire(expiring)
    async with SessionLocal() as db:
        assert await service.release_expired(db, now=NOW) == 1
    assert await counter(tier) == 8

    async with SessionLocal() as db:
        await service.cancel_order(db, b, cancelling.id, now=NOW)
    assert await counter(tier) == 10


async def test_unselling_seats_gives_them_back() -> None:
    """A refund before the event puts its sold seats back on sale (D-061), and in the gate."""
    _, (tier,) = await make_event(tiers=[{"quantity": 10, "reserved_count": 2, "sold_count": 2}])
    await set_counter(tier, 8)
    async with SessionLocal() as db:
        await inventory.unsell_seats(db, {tier.id: 2})
        await db.commit()
    assert await counter(tier) == 10
    assert await tier_counts(tier) == (0, 0)


async def test_give_back_never_creates_a_counter() -> None:
    tier_id = uuid.uuid4()
    await gate.give_back({tier_id: 3})
    assert await redis_client.get(gate.key(tier_id)) is None


async def test_resync_fixes_drift_and_skips_tiers_not_on_sale() -> None:
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    _, (draft_tier,) = await make_event(tiers=[{"quantity": 5}], status=EventStatus.DRAFT)
    _, (past_tier,) = await make_event(tiers=[{"quantity": 5}], starts_in=-timedelta(hours=1))
    (buyer,) = await make_users(1)
    await hold(buyer, body(event, [(tier, 4)]))
    await set_counter(tier, 1)  # drifted low: a false "sold out" for 2 seats

    assert await resync() == 1

    assert await counter(tier) == 6
    assert 0 < await redis_client.ttl(gate.key(tier.id)) <= gate.TTL_SECONDS
    assert await counter(draft_tier) is None
    assert await counter(past_tier) is None


@pytest.mark.parametrize("gate_on", [False, True], ids=["gate-off", "gate-on"])
async def test_fifty_buyers_race_for_ten_seats(
    gate_on: bool, monkeypatch: pytest.MonkeyPatch, reservations: list[uuid.UUID]
) -> None:
    monkeypatch.setattr(get_settings(), "redis_gate_enabled", gate_on)
    event, (tier,) = await make_event(tiers=[{"quantity": 10}])
    buyers = await make_users(50)
    await resync()

    results = await asyncio.gather(
        *(hold(b, body(event, [(tier, 1)])) for b in buyers), return_exceptions=True
    )

    won = [r for r in results if isinstance(r, Order)]
    lost = [r for r in results if not isinstance(r, Order)]
    assert len(won) == 10
    assert len(lost) == 40 and all(isinstance(e, SoldOutError) for e in lost)
    assert await tier_counts(tier) == (10, 0)
    # With the gate, only the 10 winners ran the reservation transaction.
    assert len(reservations) == (10 if gate_on else 50)
    if gate_on:
        assert await counter(tier) == 0
