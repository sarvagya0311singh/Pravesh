"""Public inventory functions of the events module, for the booking module (D-003, D-035).

Booking never touches events tables directly; it calls these, inside its own transaction
(the caller's AsyncSession). Every counter change is a single conditional UPDATE, so two
checkouts can never both take the last seat: Postgres serialises the row updates and the
WHERE clause re-checks the condition on the latest committed value.

Lock order, the same everywhere so transactions can't deadlock: the event row, then orders,
then tiers in ascending id order, then promo codes.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.events.hooks import (
    EventChange,
    after_event_cancelled,
    counts_ticket_holders,
    on_event_cancelled,
    on_event_changed,
    on_seats_released,
    run_cancel_hooks,
    run_seat_hooks,
)
from app.modules.events.models import Event, EventStatus, PromoCode, PromoKind, TicketTier
from app.modules.events.public import SaleState, sale_state


@dataclass(frozen=True)
class CheckoutTier:
    id: uuid.UUID
    name: str
    price_paise: int
    remaining: int
    sale_state: SaleState
    sort_order: int


@dataclass(frozen=True)
class CheckoutEvent:
    id: uuid.UUID
    slug: str
    title: str
    status: EventStatus
    starts_at: datetime
    ends_at: datetime
    timezone: str
    organiser_id: uuid.UUID
    tiers: tuple[CheckoutTier, ...]


@dataclass(frozen=True)
class EventBrief:
    """What an order needs to show about its event."""

    id: uuid.UUID
    slug: str
    title: str
    starts_at: datetime
    timezone: str
    venue_name: str
    city: str


@dataclass(frozen=True)
class EventDetails:
    """What a ticket (screen or email) shows about its event."""

    id: uuid.UUID
    slug: str
    title: str
    status: EventStatus
    starts_at: datetime
    ends_at: datetime
    timezone: str
    venue_name: str
    venue_address: str
    city: str


@dataclass(frozen=True)
class Promo:
    id: uuid.UUID
    code: str
    kind: PromoKind
    value: int
    max_uses: int | None
    used_count: int
    valid_from: datetime | None
    valid_until: datetime | None
    is_active: bool


@dataclass(frozen=True)
class Reserved:
    """A tier's name and price read in the same statement that took the seats."""

    tier_id: uuid.UUID
    name: str
    price_paise: int


def _snapshot(event: Event, now: datetime) -> CheckoutEvent:
    return CheckoutEvent(
        id=event.id,
        slug=event.slug,
        title=event.title,
        status=event.status,
        starts_at=event.starts_at,
        ends_at=event.ends_at,
        timezone=event.timezone,
        organiser_id=event.organiser_id,
        tiers=tuple(
            CheckoutTier(
                id=t.id,
                name=t.name,
                price_paise=t.price_paise,
                remaining=t.quantity - t.reserved_count,
                sale_state=sale_state(t, event, now),
                sort_order=t.sort_order,
            )
            for t in event.tiers
        ),
    )


async def checkout_event(db: AsyncSession, slug: str, now: datetime) -> CheckoutEvent | None:
    """An event and its tiers as checkout sees them (a read; nothing is locked)."""
    event = await db.scalar(
        select(Event)
        .where(Event.slug == slug)
        .options(selectinload(Event.tiers))
        .execution_options(populate_existing=True)
    )
    return _snapshot(event, now) if event else None


async def event_briefs(db: AsyncSession, ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, EventBrief]:
    wanted = set(ids)
    if not wanted:
        return {}
    rows = await db.scalars(select(Event).where(Event.id.in_(wanted)))
    return {
        e.id: EventBrief(
            id=e.id,
            slug=e.slug,
            title=e.title,
            starts_at=e.starts_at,
            timezone=e.timezone,
            venue_name=e.venue_name,
            city=e.city,
        )
        for e in rows
    }


async def event_details(
    db: AsyncSession, ids: Iterable[uuid.UUID]
) -> dict[uuid.UUID, EventDetails]:
    wanted = set(ids)
    if not wanted:
        return {}
    rows = await db.scalars(select(Event).where(Event.id.in_(wanted)))
    return {e.id: _details(e) for e in rows}


def _details(e: Event) -> EventDetails:
    return EventDetails(
        id=e.id,
        slug=e.slug,
        title=e.title,
        status=e.status,
        starts_at=e.starts_at,
        ends_at=e.ends_at,
        timezone=e.timezone,
        venue_name=e.venue_name,
        venue_address=e.venue_address,
        city=e.city,
    )


async def published_starting_between(
    db: AsyncSession, after: datetime, until: datetime
) -> list[EventDetails]:
    """Published events starting after `after` and no later than `until` (the reminder cron,
    Milestone 11). Drafts, cancelled events and events already under way are never in it."""
    rows = await db.scalars(
        select(Event)
        .where(
            Event.status == EventStatus.PUBLISHED,
            Event.starts_at > after,
            Event.starts_at <= until,
        )
        .order_by(Event.starts_at)
    )
    return [_details(e) for e in rows]


async def lock_for_booking(db: AsyncSession, event_id: uuid.UUID) -> EventStatus | None:
    """Share-lock the event row for the rest of the checkout transaction and return its
    current status. Many checkouts can hold it at once; cancelling the event (an exclusive
    lock) waits for them, and a checkout that starts after a cancel sees "cancelled". So a
    hold can't slip in beside a cancellation and survive it."""
    return await db.scalar(
        select(Event.status).where(Event.id == event_id).with_for_update(read=True)
    )


async def reserve_seats(db: AsyncSession, tier_id: uuid.UUID, quantity: int) -> Reserved | None:
    """Take `quantity` seats of a tier, or None if there aren't enough. One statement: the
    row lock and the availability check happen together, so this can't oversell."""
    row = (
        await db.execute(
            update(TicketTier)
            .where(
                TicketTier.id == tier_id,
                TicketTier.reserved_count + quantity <= TicketTier.quantity,
            )
            .values(reserved_count=TicketTier.reserved_count + quantity)
            .returning(TicketTier.id, TicketTier.name, TicketTier.price_paise)
        )
    ).one_or_none()
    return Reserved(tier_id=row[0], name=row[1], price_paise=row[2]) if row else None


async def remaining_seats(db: AsyncSession, tier_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, int]:
    rows = await db.execute(
        select(TicketTier.id, TicketTier.quantity - TicketTier.reserved_count).where(
            TicketTier.id.in_(set(tier_ids))
        )
    )
    return {tier_id: max(left, 0) for tier_id, left in rows}


async def release_seats(db: AsyncSession, quantities: Mapping[uuid.UUID, int]) -> None:
    """Give seats back (expired or cancelled holds), in ascending tier id order."""
    for tier_id in sorted(quantities):
        quantity = quantities[tier_id]
        if quantity > 0:
            await db.execute(
                update(TicketTier)
                .where(TicketTier.id == tier_id)
                .values(reserved_count=TicketTier.reserved_count - quantity)
            )
    await run_seat_hooks(quantities)


async def sell_seats(db: AsyncSession, quantities: Mapping[uuid.UUID, int]) -> None:
    """Move reserved seats to sold when an order is paid (D-042). reserved_count already
    counts them; the CHECK sold_count <= reserved_count guards the arithmetic."""
    for tier_id in sorted(quantities):
        quantity = quantities[tier_id]
        if quantity > 0:
            await db.execute(
                update(TicketTier)
                .where(TicketTier.id == tier_id)
                .values(sold_count=TicketTier.sold_count + quantity)
            )


async def unsell_seats(db: AsyncSession, quantities: Mapping[uuid.UUID, int]) -> None:
    """A refunded order's seats go back on sale before the event (D-061): sold and reserved
    both go down, in ascending tier id order. The CHECKs keep both counters >= 0."""
    for tier_id in sorted(quantities):
        quantity = quantities[tier_id]
        if quantity > 0:
            await db.execute(
                update(TicketTier)
                .where(TicketTier.id == tier_id)
                .values(
                    sold_count=TicketTier.sold_count - quantity,
                    reserved_count=TicketTier.reserved_count - quantity,
                )
            )
    await run_seat_hooks(quantities)


async def gate_counts(db: AsyncSession, now: datetime) -> dict[uuid.UUID, int]:
    """Seats left (quantity minus reserved) for every tier of a published event that hasn't
    started: what booking's fast gate (D-067) resyncs its Redis counters to."""
    rows = await db.execute(
        select(TicketTier.id, TicketTier.quantity - TicketTier.reserved_count)
        .join(Event, Event.id == TicketTier.event_id)
        .where(Event.status == EventStatus.PUBLISHED, Event.starts_at > now)
    )
    return {tier_id: max(left, 0) for tier_id, left in rows}


async def find_promo(db: AsyncSession, event_id: uuid.UUID, code: str) -> Promo | None:
    promo = await db.scalar(
        select(PromoCode)
        .where(PromoCode.event_id == event_id, PromoCode.code == code.strip().upper())
        .execution_options(populate_existing=True)
    )
    if promo is None:
        return None
    return Promo(
        id=promo.id,
        code=promo.code,
        kind=promo.kind,
        value=promo.value,
        max_uses=promo.max_uses,
        used_count=promo.used_count,
        valid_from=promo.valid_from,
        valid_until=promo.valid_until,
        is_active=promo.is_active,
    )


async def reserve_promo_use(db: AsyncSession, promo_id: uuid.UUID) -> bool:
    """Take one use of a promo code, or False if it is used up or switched off."""
    row = (
        await db.execute(
            update(PromoCode)
            .where(
                PromoCode.id == promo_id,
                PromoCode.is_active.is_(True),
                (PromoCode.max_uses.is_(None)) | (PromoCode.used_count < PromoCode.max_uses),
            )
            .values(used_count=PromoCode.used_count + 1)
            .returning(PromoCode.id)
        )
    ).one_or_none()
    return row is not None


async def retake_promo_use(db: AsyncSession, promo_id: uuid.UUID) -> bool:
    """Take a use back for an order that was paid after its hold ended (D-044). The buyer
    already paid the discounted price, so the code being switched off or out of its window
    doesn't matter. The database's CHECK used_count <= max_uses still applies, so a code
    that is fully used returns False and the use simply isn't counted."""
    row = (
        await db.execute(
            update(PromoCode)
            .where(
                PromoCode.id == promo_id,
                (PromoCode.max_uses.is_(None)) | (PromoCode.used_count < PromoCode.max_uses),
            )
            .values(used_count=PromoCode.used_count + 1)
            .returning(PromoCode.id)
        )
    ).one_or_none()
    return row is not None


async def release_promo_uses(db: AsyncSession, uses: Mapping[uuid.UUID, int]) -> None:
    for promo_id in sorted(uses):
        if uses[promo_id] > 0:
            await db.execute(
                update(PromoCode)
                .where(PromoCode.id == promo_id)
                .values(used_count=PromoCode.used_count - uses[promo_id])
            )


# Re-exported for booking: registering a callback for event cancellations (D-038).
__all__ = [
    "CheckoutEvent",
    "CheckoutTier",
    "EventBrief",
    "EventChange",
    "EventDetails",
    "EventStatus",
    "Promo",
    "Reserved",
    "after_event_cancelled",
    "checkout_event",
    "counts_ticket_holders",
    "event_briefs",
    "event_details",
    "find_promo",
    "gate_counts",
    "lock_for_booking",
    "on_event_cancelled",
    "on_event_changed",
    "on_seats_released",
    "published_starting_between",
    "release_promo_uses",
    "release_seats",
    "remaining_seats",
    "reserve_promo_use",
    "reserve_seats",
    "retake_promo_use",
    "run_cancel_hooks",
    "sell_seats",
    "unsell_seats",
]
