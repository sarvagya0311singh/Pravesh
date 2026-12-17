"""Checkout: quotes, seat holds, releases (D-035, D-036, D-037).

How a hold is made (create_hold), in plain steps:
1. Read the event and check the request (tiers, limits, sale windows). Nothing is locked.
2. Release this event's expired holds in their own short transaction, so seats that should
   be free are free before anyone is told "sold out" (the cron job may be late).
3. In ONE transaction:
   - share-lock the event row (a cancellation can't slip in beside us),
   - insert the order (the database's unique indexes stop a second active hold per buyer
     per event, and a reused idempotency key),
   - take seats tier by tier, in tier id order, each with one conditional UPDATE
     ("add q if reserved + q <= quantity"); if any tier says no, everything rolls back,
   - take a promo use the same way,
   - price the order from the prices read by those same statements, and commit.
   No network calls happen inside it.
   Before that transaction, the Redis fast gate (D-067, gate.py) may answer "sold out" on its
   own; seats it let through are given back if the transaction doesn't commit.

`now` is passed in everywhere (an injectable clock), so tests can move time.
"""

import hashlib
import json
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import (
    ConflictError,
    DomainError,
    FieldError,
    FieldsError,
    NotFoundError,
    RuleError,
)
from app.modules.booking import gate
from app.modules.booking.models import MAX_TICKETS_PER_ORDER, Order, OrderItem, OrderStatus
from app.modules.booking.schemas import CheckoutIn
from app.modules.events import inventory
from app.modules.events.inventory import CheckoutEvent, CheckoutTier, Promo
from app.modules.events.models import EventStatus, PromoKind
from app.modules.events.public import SaleState
from app.modules.events.timeutil import now_utc

ORDER_NOT_FOUND = "Order not found."
ONE_HOLD = (
    "You already have tickets on hold for this event. Finish or cancel that order before "
    "starting another."
)
KEY_REUSED = (
    "This checkout was already sent with different tickets. Start a new checkout to change "
    "your selection."
)
MIN_PRICE_PER_TICKET = 100  # ₹1 (D-037)

_ONE_HOLD_INDEX = "uq_orders_one_active_hold"


class SoldOutError(FieldsError):
    """Not enough seats left in one or more tiers. Each issue is keyed by tier id."""

    status_code = 409


@dataclass(frozen=True)
class Line:
    tier_id: uuid.UUID | None
    tier_name: str
    quantity: int
    unit_price_paise: int

    @property
    def total(self) -> int:
        return self.quantity * self.unit_price_paise


@dataclass(frozen=True)
class Quote:
    lines: list[Line]
    subtotal_paise: int
    discount_paise: int
    total_paise: int
    promo_code: str | None

    @property
    def ticket_count(self) -> int:
        return sum(line.quantity for line in self.lines)


# --- Pricing (D-037) ----------------------------------------------------------------------


def discount_for(subtotal: int, tickets: int, promo: Promo | None) -> int:
    """Percent rounds down to whole paise; never below ₹1 per ticket."""
    if promo is None:
        return 0
    raw = subtotal * promo.value // 100 if promo.kind == PromoKind.PERCENT else promo.value
    return max(0, min(raw, subtotal - MIN_PRICE_PER_TICKET * tickets))


def price(lines: list[Line], promo: Promo | None) -> Quote:
    subtotal = sum(line.total for line in lines)
    tickets = sum(line.quantity for line in lines)
    discount = discount_for(subtotal, tickets, promo)
    return Quote(
        lines=lines,
        subtotal_paise=subtotal,
        discount_paise=discount,
        total_paise=subtotal - discount,
        promo_code=promo.code if promo else None,
    )


# --- Checks -------------------------------------------------------------------------------


def _check_event(event: CheckoutEvent | None, now: datetime) -> CheckoutEvent:
    if event is None or event.status == EventStatus.DRAFT:
        raise NotFoundError("Event not found.")
    if event.status == EventStatus.CANCELLED:
        raise RuleError("This event was cancelled, so tickets are no longer on sale.")
    if now >= event.starts_at:
        raise RuleError("Ticket sales for this event have closed.")
    return event


def _check_items(event: CheckoutEvent, body: CheckoutIn) -> list[tuple[CheckoutTier, int]]:
    ids = [item.tier_id for item in body.items]
    if len(set(ids)) != len(ids):
        raise FieldError("items", "Choose each ticket tier once.")
    tiers = {t.id: t for t in event.tiers}
    chosen: list[tuple[CheckoutTier, int]] = []
    for item in body.items:
        tier = tiers.get(item.tier_id)
        if tier is None:
            raise FieldError("items", "That ticket tier isn't part of this event.")
        if tier.sale_state == SaleState.NOT_STARTED:
            raise FieldError("items", f"{tier.name} isn't on sale yet.")
        if tier.sale_state == SaleState.ENDED:
            raise FieldError("items", f"{tier.name} is no longer on sale.")
        chosen.append((tier, item.quantity))
    if sum(q for _, q in chosen) > MAX_TICKETS_PER_ORDER:
        raise FieldError(
            "items", f"You can book up to {MAX_TICKETS_PER_ORDER} tickets in one order."
        )
    return chosen


def _sold_out(tiers: list[tuple[CheckoutTier, int]], left: dict[uuid.UUID, int]) -> SoldOutError:
    issues: list[tuple[tuple[str, ...], str]] = []
    for tier, wanted in tiers:
        remaining = left.get(tier.id, 0)
        if remaining < wanted:
            message = (
                f"{tier.name} is sold out."
                if remaining == 0
                else f"Only {remaining} left for {tier.name}."
            )
            issues.append((("items", str(tier.id)), message))
    return SoldOutError(issues or [(("items",), "Those seats were just taken. Try again.")])


async def _check_promo(
    db: AsyncSession,
    user_id: uuid.UUID,
    event_id: uuid.UUID,
    code: str,
    now: datetime,
    *,
    exclude_order: uuid.UUID | None = None,
) -> Promo:
    promo = await inventory.find_promo(db, event_id, code)
    if promo is None:
        raise FieldError("promo_code", f"{code} isn't a code for this event.")
    if not promo.is_active:
        raise FieldError("promo_code", "This code isn't active.")
    if promo.valid_from is not None and now < promo.valid_from:
        raise FieldError("promo_code", "This code isn't valid yet.")
    if promo.valid_until is not None and now >= promo.valid_until:
        raise FieldError("promo_code", "This code has expired.")
    if promo.max_uses is not None and promo.used_count >= promo.max_uses:
        raise FieldError("promo_code", "This code has been fully used.")
    used = select(Order.id).where(
        Order.user_id == user_id,
        Order.promo_code_id == promo.id,
        Order.status.in_([OrderStatus.PENDING_PAYMENT, OrderStatus.PAID]),
    )
    if exclude_order is not None:
        used = used.where(Order.id != exclude_order)
    if await db.scalar(used.limit(1)) is not None:
        raise FieldError("promo_code", "You've already used this code for this event.")
    return promo


# --- Quote --------------------------------------------------------------------------------


async def quote(db: AsyncSession, user_id: uuid.UUID, body: CheckoutIn, *, now: datetime) -> Quote:
    """The same price a hold would get, without reserving anything."""
    event = _check_event(await inventory.checkout_event(db, body.event_slug, now), now)
    chosen = _check_items(event, body)
    left = {t.id: t.remaining for t, _ in chosen}
    if any(left[t.id] < q for t, q in chosen):
        raise _sold_out(chosen, left)
    promo = (
        await _check_promo(db, user_id, event.id, body.promo_code, now) if body.promo_code else None
    )
    lines = [Line(t.id, t.name, q, t.price_paise) for t, q in chosen]
    return price(lines, promo)


# --- Holds --------------------------------------------------------------------------------


def request_hash(body: CheckoutIn) -> str:
    canonical = {
        "event": body.event_slug,
        "items": sorted((str(i.tier_id), i.quantity) for i in body.items),
        "promo": body.promo_code,
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()


async def load_order(db: AsyncSession, order_id: uuid.UUID) -> Order | None:
    return await db.scalar(
        select(Order).where(Order.id == order_id).execution_options(populate_existing=True)
    )


async def _by_key(db: AsyncSession, user_id: uuid.UUID, key: str) -> Order | None:
    return await db.scalar(
        select(Order)
        .where(Order.user_id == user_id, Order.idempotency_key == key)
        .execution_options(populate_existing=True)
    )


def _replay(order: Order, fingerprint: str) -> Order:
    if order.request_hash != fingerprint:
        raise ConflictError(KEY_REUSED)
    return order


async def _active_hold(db: AsyncSession, user_id: uuid.UUID, event_id: uuid.UUID) -> Order | None:
    return await db.scalar(
        select(Order).where(
            Order.user_id == user_id,
            Order.event_id == event_id,
            Order.status == OrderStatus.PENDING_PAYMENT,
        )
    )


async def _reserve(
    db: AsyncSession,
    user_id: uuid.UUID,
    event: CheckoutEvent,
    chosen: list[tuple[CheckoutTier, int]],
    promo_code: str | None,
    *,
    key: str,
    fingerprint: str,
    now: datetime,
    hold_minutes: int,
) -> Order:
    """The one transaction that takes seats. Raises before commit if anything is missing."""
    status = await inventory.lock_for_booking(db, event.id)
    if status != EventStatus.PUBLISHED:
        raise RuleError("This event was cancelled, so tickets are no longer on sale.")

    order = Order(
        user_id=user_id,
        event_id=event.id,
        status=OrderStatus.PENDING_PAYMENT,
        hold_expires_at=now + timedelta(minutes=hold_minutes),
        subtotal_paise=0,
        discount_paise=0,
        total_paise=0,
        idempotency_key=key,
        request_hash=fingerprint,
        items=[],  # an empty, loaded collection: no lazy load after the flush
    )
    db.add(order)
    await db.flush()  # unique indexes speak now: one active hold, one order per key

    taken: dict[uuid.UUID, inventory.Reserved] = {}
    for tier, quantity in sorted(chosen, key=lambda pair: pair[0].id):
        reserved = await inventory.reserve_seats(db, tier.id, quantity)
        if reserved is None:
            raise _sold_out(chosen, await inventory.remaining_seats(db, [t.id for t, _ in chosen]))
        taken[tier.id] = reserved

    promo = None
    if promo_code:
        promo = await _check_promo(db, user_id, event.id, promo_code, now, exclude_order=order.id)
        if not await inventory.reserve_promo_use(db, promo.id):
            raise FieldError("promo_code", "This code has been fully used.")

    # Prices come from the rows we just updated, not from the request or an earlier read.
    lines = [
        Line(tier.id, taken[tier.id].name, quantity, taken[tier.id].price_paise)
        for tier, quantity in sorted(chosen, key=lambda pair: pair[0].sort_order)
    ]
    priced = price(lines, promo)
    order.subtotal_paise = priced.subtotal_paise
    order.discount_paise = priced.discount_paise
    order.total_paise = priced.total_paise
    order.promo_code_id = promo.id if promo else None
    order.promo_code = promo.code if promo else None
    order.promo_use_counted = promo is not None
    order.items.extend(
        OrderItem(
            tier_id=line.tier_id,
            tier_name=line.tier_name,
            quantity=line.quantity,
            unit_price_paise=line.unit_price_paise,
            position=position,
        )
        for position, line in enumerate(lines)
    )
    await db.flush()
    return order


def _constraint(exc: IntegrityError) -> str:
    orig = exc.orig
    name = getattr(orig, "constraint_name", None) or getattr(
        getattr(orig, "__cause__", None), "constraint_name", None
    )
    return name or str(orig)


async def create_hold_result(
    db: AsyncSession,
    user_id: uuid.UUID,
    body: CheckoutIn,
    *,
    idempotency_key: str,
    now: datetime,
    hold_minutes: int | None = None,
) -> tuple[Order, bool]:
    """Create a hold, or return the one this idempotency key already made.
    Returns (order, created)."""
    key = idempotency_key.strip()
    if not 1 <= len(key) <= 100:
        raise FieldError("idempotency_key", "Send an Idempotency-Key of 1 to 100 characters.")
    fingerprint = request_hash(body)
    minutes = hold_minutes if hold_minutes is not None else get_settings().hold_minutes

    existing = await _by_key(db, user_id, key)
    if existing is not None:
        return _replay(existing, fingerprint), False

    event = _check_event(await inventory.checkout_event(db, body.event_slug, now), now)
    chosen = _check_items(event, body)
    await db.commit()  # end the read-only transaction

    # Seats from expired holds come back first, in their own committed transaction.
    await release_expired(db, now=now, event_id=event.id)

    # The fast gate: a sold-out answer from Redis spares the reservation transaction.
    wanted: Counter[uuid.UUID] = Counter()
    for tier, quantity in chosen:
        wanted[tier.id] += quantity
    passed = await gate.take(wanted)
    if passed.state == gate.GateState.SOLD_OUT:
        raise _sold_out(chosen, passed.left)

    committed = False
    try:
        order = await _reserve(
            db,
            user_id,
            event,
            chosen,
            body.promo_code,
            key=key,
            fingerprint=fingerprint,
            now=now,
            hold_minutes=minutes,
        )
        await db.commit()
        committed = True
    except IntegrityError as exc:
        await db.rollback()
        # A twin request with the same key won the race: answer with its order.
        existing = await _by_key(db, user_id, key)
        if existing is not None:
            return _replay(existing, fingerprint), False
        if _constraint(exc) == _ONE_HOLD_INDEX:
            active = await _active_hold(db, user_id, event.id)
            raise ConflictError(
                ONE_HOLD, extra={"order_id": str(active.id)} if active else None
            ) from None
        raise
    except DomainError:
        await db.rollback()
        raise
    finally:
        if not committed:  # Postgres said no (or the request failed): the gate gets them back
            await gate.give_back(passed.taken)

    loaded = await load_order(db, order.id)
    assert loaded is not None
    return loaded, True


async def create_hold(
    db: AsyncSession,
    user_id: uuid.UUID,
    body: CheckoutIn,
    *,
    idempotency_key: str,
    now: datetime,
    hold_minutes: int | None = None,
) -> Order:
    order, _ = await create_hold_result(
        db, user_id, body, idempotency_key=idempotency_key, now=now, hold_minutes=hold_minutes
    )
    return order


# --- Releasing (D-035) --------------------------------------------------------------------


async def _release(
    db: AsyncSession, orders: list[Order], status: OrderStatus, now: datetime
) -> int:
    """Give back the seats and promo uses of locked, still-pending orders. Totals are summed
    first and applied tier by tier in id order (the deadlock-free order)."""
    seats: Counter[uuid.UUID] = Counter()
    uses: Counter[uuid.UUID] = Counter()
    pending = [o for o in orders if o.status == OrderStatus.PENDING_PAYMENT]
    for order in pending:
        for item in order.items:
            if item.tier_id is not None:
                seats[item.tier_id] += item.quantity
        if order.promo_code_id is not None:
            uses[order.promo_code_id] += 1
    await inventory.release_seats(db, seats)
    await inventory.release_promo_uses(db, uses)
    for order in pending:
        order.status = status
        order.promo_use_counted = False
        if status == OrderStatus.CANCELLED:
            order.cancelled_at = now
    await db.flush()
    return len(pending)


async def release_expired(
    db: AsyncSession,
    *,
    now: datetime,
    event_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    limit: int = 500,
) -> int:
    """Expire holds whose time is up, in one batch, and commit. Rows another transaction is
    already releasing are skipped (SKIP LOCKED), and the status re-check means an order is
    released at most once. Returns how many were released."""
    stmt = (
        select(Order)
        .where(Order.status == OrderStatus.PENDING_PAYMENT, Order.hold_expires_at <= now)
        .order_by(Order.hold_expires_at, Order.id)
        .limit(limit)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    )
    if event_id is not None:
        stmt = stmt.where(Order.event_id == event_id)
    if user_id is not None:
        stmt = stmt.where(Order.user_id == user_id)
    orders = list((await db.scalars(stmt)).all())
    released = await _release(db, orders, OrderStatus.EXPIRED, now) if orders else 0
    await db.commit()
    return released


async def release_event_holds(db: AsyncSession, event_id: uuid.UUID) -> int:
    """Cancel every pending hold of an event (D-038). Runs inside the caller's transaction
    (the event cancellation), which commits."""
    orders = list(
        (
            await db.scalars(
                select(Order)
                .where(Order.event_id == event_id, Order.status == OrderStatus.PENDING_PAYMENT)
                .order_by(Order.id)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
        ).all()
    )
    return await _release(db, orders, OrderStatus.CANCELLED, now_utc()) if orders else 0


inventory.on_event_cancelled(release_event_holds)


# --- Orders -------------------------------------------------------------------------------


async def _own_order_locked(db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID) -> Order:
    order = await db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError(ORDER_NOT_FOUND)
    return order


async def get_order(
    db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID, *, now: datetime
) -> Order:
    """One of the buyer's own orders (others are 404). A hold whose time is up is released
    on the spot, so the buyer never sees a stale "pending"."""
    order = await db.scalar(
        select(Order)
        .where(Order.id == order_id, Order.user_id == user_id)
        .execution_options(populate_existing=True)
    )
    if order is None:
        raise NotFoundError(ORDER_NOT_FOUND)
    if order.status == OrderStatus.PENDING_PAYMENT and order.hold_expires_at <= now:
        await release_expired(db, now=now, user_id=user_id, event_id=order.event_id)
        order = await load_order(db, order_id)
        assert order is not None
    return order


async def cancel_order(
    db: AsyncSession, user_id: uuid.UUID, order_id: uuid.UUID, *, now: datetime
) -> Order:
    """Release a pending hold. Cancelling again (or an expired hold) changes nothing."""
    order = await _own_order_locked(db, user_id, order_id)
    if order.status == OrderStatus.PENDING_PAYMENT:
        expired = order.hold_expires_at <= now
        await _release(db, [order], OrderStatus.EXPIRED if expired else OrderStatus.CANCELLED, now)
    elif order.status in (OrderStatus.PAID, OrderStatus.REFUND_PENDING, OrderStatus.REFUNDED):
        await db.rollback()
        raise ConflictError("This order is paid, so it can't be cancelled here.")
    await db.commit()
    loaded = await load_order(db, order_id)
    assert loaded is not None
    return loaded


async def list_orders(db: AsyncSession, user_id: uuid.UUID, *, now: datetime) -> list[Order]:
    """The buyer's orders, newest first (expired holds are settled first)."""
    await release_expired(db, now=now, user_id=user_id)
    return list(
        (
            await db.scalars(
                select(Order)
                .where(Order.user_id == user_id)
                .order_by(Order.created_at.desc(), Order.id.desc())
                .execution_options(populate_existing=True)
            )
        ).all()
    )
