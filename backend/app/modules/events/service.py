"""Events business logic for organisers (D-026, D-027, D-028, D-028b).

Callers pass an Actor (the logged-in user's id and whether they are an admin); this module
never touches identity's tables (D-003).
"""

import asyncio
import re
import secrets
import string
import unicodedata
import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.errors import ConflictError, FieldError, ForbiddenError, NotFoundError, RuleError
from app.core.storage import Storage
from app.modules.events import hooks, images
from app.modules.events.models import Event, EventStatus, PromoCode, PromoKind, TicketTier
from app.modules.events.schemas import (
    EventCreate,
    EventUpdate,
    PromoCreate,
    PromoUpdate,
    TierCreate,
    TierOrder,
    TierUpdate,
)
from app.modules.events.timeutil import event_when, now_utc, to_local, to_utc

# One cover is processed at a time: decoding a large image can take a few hundred MB, and the
# free Render plan has 512 MB for everything (Milestone 14, D-085). A second upload waits.
_image_slot = asyncio.Semaphore(1)


@dataclass(frozen=True)
class Actor:
    id: uuid.UUID
    is_admin: bool


NOT_FOUND = "Event not found."


# --- Slugs -------------------------------------------------------------------------------

_SUFFIX_ALPHABET = string.ascii_lowercase + string.digits


def make_slug(title: str) -> str:
    """'Diljit Live: Mumbai!' -> 'diljit-live-mumbai-k3x9q2'. The suffix keeps it unique."""
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode()
    base = re.sub(r"[^a-z0-9]+", "-", ascii_title.lower()).strip("-")[:60].rstrip("-")
    suffix = "".join(secrets.choice(_SUFFIX_ALPHABET) for _ in range(6))
    return f"{base or 'event'}-{suffix}"


# --- Loading with ownership --------------------------------------------------------------


async def get_event(
    db: AsyncSession, event_id: uuid.UUID, actor: Actor, *, write: bool = False
) -> Event:
    """Load an event with its tiers and promo codes.

    Organisers only ever see their own events: anyone else's is a 404, so ids can't be probed
    (D-028). Admins can read every event but change only their own. Writes lock the event
    row, so concurrent tier changes can't push the total past capacity.
    """
    stmt = (
        select(Event)
        .where(Event.id == event_id)
        .options(selectinload(Event.tiers), selectinload(Event.promo_codes))
    )
    if write:
        stmt = stmt.with_for_update(of=Event)
    event = await db.scalar(stmt)
    if event is None:
        raise NotFoundError(NOT_FOUND)
    if event.organiser_id != actor.id:
        if not actor.is_admin:
            raise NotFoundError(NOT_FOUND)
        if write:
            raise ForbiddenError("Only the event's organiser can change it.")
    return event


def _ensure_editable(event: Event) -> None:
    if event.status == EventStatus.CANCELLED:
        raise ConflictError("This event is cancelled, so it can't be changed.")


async def _reload(db: AsyncSession, event: Event) -> Event:
    """Commit, then load fresh state (server-set columns like updated_at expire on commit;
    async code can't lazy-load them later)."""
    await db.commit()
    await db.refresh(event)
    await db.refresh(event, attribute_names=["tiers", "promo_codes"])
    return event


async def list_events(db: AsyncSession, actor: Actor, *, all_events: bool = False) -> list[Event]:
    stmt = select(Event).options(selectinload(Event.tiers)).order_by(Event.starts_at.desc())
    if not (all_events and actor.is_admin):
        stmt = stmt.where(Event.organiser_id == actor.id)
    return list((await db.scalars(stmt)).all())


# --- Events ------------------------------------------------------------------------------


async def create_event(db: AsyncSession, actor: Actor, body: EventCreate) -> Event:
    event = Event(
        organiser_id=actor.id,
        slug=make_slug(body.title),
        title=body.title,
        category=body.category,
        description=body.description,
        venue_name=body.venue_name,
        venue_address=body.venue_address,
        city=body.city,
        timezone=body.timezone,
        starts_at=to_utc(body.starts_at_local, body.timezone),
        ends_at=to_utc(body.ends_at_local, body.timezone),
        capacity=body.capacity,
        status=EventStatus.DRAFT,
    )
    db.add(event)
    await db.flush()
    return await _reload(db, event)


def _total_quantity(event: Event, *, excluding: TicketTier | None = None) -> int:
    return sum(t.quantity for t in event.tiers if t is not excluding)


# --- What a change tells ticket holders (Milestone 11) -----------------------------------

# The fields buyers are emailed about, in the email's order. Title, description, category,
# capacity and cover changes don't change where or when anyone needs to be.
CHANGE_LABELS = {
    "starts": "Starts",
    "ends": "Ends",
    "venue_name": "Venue",
    "venue_address": "Address",
    "city": "City",
}
NOT_GIVEN = "Not given"


@dataclass(frozen=True)
class FieldChange:
    field: str
    label: str
    old: str
    new: str


def _where_and_when(event: Event) -> dict[str, str]:
    """What a buyer sees of these fields. Times are compared as shown in the event's own zone,
    so a time zone renamed to an identical one isn't a change."""
    return {
        "starts": event_when(event.starts_at, event.timezone),
        "ends": event_when(event.ends_at, event.timezone),
        "venue_name": event.venue_name.strip(),
        "venue_address": event.venue_address.strip(),
        "city": event.city.strip(),
    }


def _changes(before: dict[str, str], event: Event) -> list[FieldChange]:
    after = _where_and_when(event)
    return [
        FieldChange(field, label, before[field] or NOT_GIVEN, after[field] or NOT_GIVEN)
        for field, label in CHANGE_LABELS.items()
        if before[field] != after[field]
    ]


def _change_payload(event: Event, changes: list[FieldChange]) -> dict[str, object]:
    return {
        "event": {
            "title": event.title,
            "when": event_when(event.starts_at, event.timezone),
            "ends": event_when(event.ends_at, event.timezone),
            "venue_name": event.venue_name,
            "venue_address": event.venue_address,
            "city": event.city,
        },
        "changes": [
            {"field": c.field, "label": c.label, "old": c.old, "new": c.new} for c in changes
        ],
        "tickets_url": f"{get_settings().frontend_url.rstrip('/')}/tickets",
    }


async def update_event(db: AsyncSession, event: Event, body: EventUpdate) -> Event:
    """Save an edit. If a published event's date, time or place changed, every ticket holder
    is emailed, queued in this same transaction (send_soon after the commit)."""
    await apply_update(db, event, body)
    return await _reload(db, event)


async def preview_update(
    db: AsyncSession, event: Event, body: EventUpdate
) -> tuple[list[FieldChange], int]:
    """What saving `body` would change for ticket holders, and how many would be emailed.
    Nothing is saved: the same checks run, then everything is rolled back."""
    try:
        changes = _apply(event, body)
        recipients = await hooks.count_ticket_holders(db, event.id)
    finally:
        await db.rollback()
    return changes, recipients


async def apply_update(db: AsyncSession, event: Event, body: EventUpdate) -> list[FieldChange]:
    """Apply an edit in the caller's transaction (no commit) and queue the change emails."""
    changes = _apply(event, body)
    if changes:
        await hooks.run_change_hooks(
            db,
            hooks.EventChange(
                change_id=uuid.uuid7(), event_id=event.id, payload=_change_payload(event, changes)
            ),
        )
    return changes


def _apply(event: Event, body: EventUpdate) -> list[FieldChange]:
    """Validate and apply an edit to the loaded event. Returns what ticket holders would be
    told about (only for published events)."""
    _ensure_editable(event)
    # Only a published event that hasn't ended yet tells its ticket holders (D-076): after
    # the end there is nobody left to warn, though the edit itself still saves.
    notify_holders = event.status == EventStatus.PUBLISHED and event.ends_at > now_utc()
    before = _where_and_when(event) if notify_holders else None
    sent = body.model_fields_set
    old_tz = event.timezone
    new_tz = body.timezone if body.timezone is not None else old_tz

    # Times are re-read as local wall-clock times, so changing only the time zone keeps
    # "8:00 PM" as 8:00 PM in the new zone.
    start_local = body.starts_at_local or to_local(event.starts_at, old_tz)
    end_local = body.ends_at_local or to_local(event.ends_at, old_tz)
    starts_at = to_utc(start_local, new_tz)
    ends_at = to_utc(end_local, new_tz)
    if ends_at <= starts_at:
        raise FieldError("ends_at_local", "The event must end after it starts.")
    if (
        event.status == EventStatus.PUBLISHED
        and starts_at != event.starts_at
        and starts_at <= now_utc()
    ):
        raise FieldError("starts_at_local", "Choose a start time in the future.")

    tier_sales: dict[uuid.UUID, tuple[datetime | None, datetime | None]] = {}
    for tier in event.tiers:
        sale_start, sale_end = (
            to_utc(to_local(t, old_tz), new_tz) if t else None
            for t in (tier.sale_starts_at, tier.sale_ends_at)
        )
        if (sale_end and sale_end > starts_at) or (sale_start and sale_start >= starts_at):
            raise FieldError(
                "starts_at_local",
                f"Ticket sales for “{tier.name}” would end after the event starts. "
                "Change that tier's sale window first.",
            )
        tier_sales[tier.id] = (sale_start, sale_end)

    if body.capacity is not None and body.capacity < _total_quantity(event):
        raise FieldError(
            "capacity",
            f"Your ticket tiers already add up to {_total_quantity(event):,}. "
            "Lower a tier's quantity first.",
        )

    for field in ("title", "category", "description", "venue_name", "venue_address", "city"):
        if field in sent and getattr(body, field) is not None:
            setattr(event, field, getattr(body, field))
    if body.capacity is not None:
        event.capacity = body.capacity
    event.timezone = new_tz
    event.starts_at, event.ends_at = starts_at, ends_at
    for tier in event.tiers:
        tier.sale_starts_at, tier.sale_ends_at = tier_sales[tier.id]

    # The slug follows the title only while it's a draft; publishing fixes it (D-026).
    if event.status == EventStatus.DRAFT and body.title is not None:
        event.slug = make_slug(body.title)
    return _changes(before, event) if before is not None else []


async def delete_event(db: AsyncSession, storage: Storage, event: Event) -> None:
    if event.status != EventStatus.DRAFT:
        raise ConflictError("Only drafts can be deleted. Cancel the event instead.")
    key = event.cover_image_key
    await db.delete(event)
    await db.commit()
    if key:
        await storage.delete(key)


def publish_problems(event: Event) -> list[str]:
    problems = []
    if not event.venue_name.strip():
        problems.append("add the venue name")
    if not event.city.strip():
        problems.append("add the city")
    if event.starts_at <= now_utc():
        problems.append("set a start time in the future")
    if not event.tiers:
        problems.append("add at least one ticket tier")
    return problems


async def publish_event(db: AsyncSession, event: Event) -> Event:
    if event.status != EventStatus.DRAFT:
        raise ConflictError(f"This event is already {event.status.value}.")
    problems = publish_problems(event)
    if problems:
        raise RuleError("This event can't be published yet: " + "; ".join(problems) + ".")
    event.status = EventStatus.PUBLISHED
    event.published_at = now_utc()
    return await _reload(db, event)


async def cancel_event(db: AsyncSession, event: Event) -> Event:
    if event.status != EventStatus.PUBLISHED:
        raise ConflictError(
            "Only published events can be cancelled. Delete a draft instead."
            if event.status == EventStatus.DRAFT
            else "This event is already cancelled."
        )
    event.status = EventStatus.CANCELLED
    event.cancelled_at = now_utc()
    # In this same transaction (D-038, D-052, D-062): pending holds are released, tickets
    # voided, and every paid order starts its refund (the jobs are queued after the commit).
    await hooks.run_cancel_hooks(db, event.id)
    return await _reload(db, event)


# --- Cover image -------------------------------------------------------------------------


async def set_cover(db: AsyncSession, storage: Storage, event: Event, data: bytes) -> Event:
    _ensure_editable(event)
    try:
        async with _image_slot:
            webp = await asyncio.to_thread(images.process_cover, data)
    except images.TooManyPixelsError as exc:
        raise FieldError(
            "file",
            f"That image is too large ({exc.limit // 1_000_000} megapixels at most). "
            "Choose a smaller one.",
        ) from None
    except images.InvalidImageError:
        raise FieldError("file", "That file isn't a JPEG, PNG or WebP image.") from None
    # Our own name, never the uploaded one (D-028b).
    key = f"covers/{event.id}/{uuid.uuid4().hex}.webp"
    await storage.save(key, webp, "image/webp")
    old = event.cover_image_key
    event.cover_image_key = key
    event = await _reload(db, event)
    if old:
        await storage.delete(old)
    return event


async def remove_cover(db: AsyncSession, storage: Storage, event: Event) -> Event:
    _ensure_editable(event)
    old = event.cover_image_key
    event.cover_image_key = None
    event = await _reload(db, event)
    if old:
        await storage.delete(old)
    return event


# --- Tiers -------------------------------------------------------------------------------


def _get_tier(event: Event, tier_id: uuid.UUID) -> TicketTier:
    for tier in event.tiers:
        if tier.id == tier_id:
            return tier
    raise NotFoundError("Ticket tier not found.")


def _check_tier(
    event: Event,
    *,
    quantity: int,
    sale_starts_at: datetime | None,
    sale_ends_at: datetime | None,
    excluding: TicketTier | None = None,
) -> None:
    if sale_starts_at and sale_ends_at and sale_ends_at <= sale_starts_at:
        raise FieldError("sale_ends_at_local", "The sale must end after it starts.")
    if sale_ends_at and sale_ends_at > event.starts_at:
        raise FieldError("sale_ends_at_local", "The sale must end by the time the event starts.")
    if sale_starts_at and sale_starts_at >= event.starts_at:
        raise FieldError("sale_starts_at_local", "The sale must start before the event starts.")
    others = _total_quantity(event, excluding=excluding)
    if others + quantity > event.capacity:
        left = max(event.capacity - others, 0)
        raise FieldError(
            "quantity",
            f"That's more than the event's capacity of {event.capacity:,}. "
            f"You have {left:,} tickets left to give out.",
        )


def _local_to_utc(event: Event, value: datetime | None) -> datetime | None:
    return to_utc(value, event.timezone) if value is not None else None


async def create_tier(db: AsyncSession, event: Event, body: TierCreate) -> Event:
    _ensure_editable(event)
    sale_starts_at = _local_to_utc(event, body.sale_starts_at_local)
    sale_ends_at = _local_to_utc(event, body.sale_ends_at_local)
    _check_tier(
        event, quantity=body.quantity, sale_starts_at=sale_starts_at, sale_ends_at=sale_ends_at
    )
    event.tiers.append(
        TicketTier(
            name=body.name,
            description=body.description,
            price_paise=body.price_paise,
            quantity=body.quantity,
            sale_starts_at=sale_starts_at,
            sale_ends_at=sale_ends_at,
            sort_order=max((t.sort_order for t in event.tiers), default=-1) + 1,
        )
    )
    return await _reload(db, event)


async def update_tier(
    db: AsyncSession, event: Event, tier_id: uuid.UUID, body: TierUpdate
) -> Event:
    _ensure_editable(event)
    tier = _get_tier(event, tier_id)
    sent = body.model_fields_set
    sale_starts_at = (
        _local_to_utc(event, body.sale_starts_at_local)
        if "sale_starts_at_local" in sent
        else tier.sale_starts_at
    )
    sale_ends_at = (
        _local_to_utc(event, body.sale_ends_at_local)
        if "sale_ends_at_local" in sent
        else tier.sale_ends_at
    )
    quantity = body.quantity if body.quantity is not None else tier.quantity
    # The event row is locked (get_event write=True) and checkout share-locks it, so this
    # reserved_count can't change under us (D-038).
    if quantity < tier.reserved_count:
        raise FieldError(
            "quantity",
            f"{tier.reserved_count:,} tickets are already reserved or sold in this tier, so "
            f"the quantity can't go below {tier.reserved_count:,}.",
        )
    _check_tier(
        event,
        quantity=quantity,
        sale_starts_at=sale_starts_at,
        sale_ends_at=sale_ends_at,
        excluding=tier,
    )
    if body.name is not None:
        tier.name = body.name
    if body.description is not None:
        tier.description = body.description
    if body.price_paise is not None:
        tier.price_paise = body.price_paise
    tier.quantity = quantity
    tier.sale_starts_at, tier.sale_ends_at = sale_starts_at, sale_ends_at
    return await _reload(db, event)


async def delete_tier(db: AsyncSession, event: Event, tier_id: uuid.UUID) -> Event:
    _ensure_editable(event)
    tier = _get_tier(event, tier_id)
    if event.status == EventStatus.PUBLISHED and len(event.tiers) == 1:
        raise ConflictError("A published event needs at least one ticket tier.")
    if tier.reserved_count > 0:
        raise ConflictError(
            "This tier has reserved or sold tickets, so it can't be deleted. "
            "Lower its quantity to stop further sales instead."
        )
    event.tiers.remove(tier)
    return await _reload(db, event)


async def reorder_tiers(db: AsyncSession, event: Event, body: TierOrder) -> Event:
    _ensure_editable(event)
    by_id = {t.id: t for t in event.tiers}
    if len(body.tier_ids) != len(by_id) or set(body.tier_ids) != set(by_id):
        raise FieldError("tier_ids", "Send every ticket tier of this event exactly once.")
    for position, tier_id in enumerate(body.tier_ids):
        by_id[tier_id].sort_order = position
    await db.flush()
    event.tiers.sort(key=lambda t: t.sort_order)
    return await _reload(db, event)


# --- Promo codes (D-027) -----------------------------------------------------------------


def _get_promo(event: Event, promo_id: uuid.UUID) -> PromoCode:
    for promo in event.promo_codes:
        if promo.id == promo_id:
            return promo
    raise NotFoundError("Promo code not found.")


def _check_code_free(event: Event, code: str, *, excluding: PromoCode | None = None) -> None:
    if any(p.code == code for p in event.promo_codes if p is not excluding):
        raise FieldError("code", f"This event already has the code {code}.")


async def _commit_promo(db: AsyncSession, event: Event, code: str) -> Event:
    try:
        return await _reload(db, event)
    except IntegrityError:  # the same code added twice at the same moment
        await db.rollback()
        raise FieldError("code", f"This event already has the code {code}.") from None


async def create_promo(db: AsyncSession, event: Event, body: PromoCreate) -> Event:
    _ensure_editable(event)
    _check_code_free(event, body.code)
    event.promo_codes.append(
        PromoCode(
            code=body.code,
            kind=body.kind,
            value=body.value,
            max_uses=body.max_uses,
            valid_from=_local_to_utc(event, body.valid_from_local),
            valid_until=_local_to_utc(event, body.valid_until_local),
            is_active=body.is_active,
        )
    )
    return await _commit_promo(db, event, body.code)


async def update_promo(
    db: AsyncSession, event: Event, promo_id: uuid.UUID, body: PromoUpdate
) -> Event:
    _ensure_editable(event)
    promo = _get_promo(event, promo_id)
    sent = body.model_fields_set
    code = body.code if body.code is not None else promo.code
    kind = body.kind if body.kind is not None else promo.kind
    value = body.value if body.value is not None else promo.value
    if kind == PromoKind.PERCENT and not 1 <= value <= 100:
        raise FieldError("value", "A percentage discount must be between 1 and 100.")
    if kind == PromoKind.FLAT and value < 100:
        raise FieldError("value", "A flat discount must be at least ₹1.")
    valid_from = (
        _local_to_utc(event, body.valid_from_local)
        if "valid_from_local" in sent
        else promo.valid_from
    )
    valid_until = (
        _local_to_utc(event, body.valid_until_local)
        if "valid_until_local" in sent
        else promo.valid_until
    )
    if valid_from and valid_until and valid_until <= valid_from:
        raise FieldError(
            "valid_until_local", "The end of the validity window must be after its start."
        )
    _check_code_free(event, code, excluding=promo)

    promo.code, promo.kind, promo.value = code, kind, value
    promo.valid_from, promo.valid_until = valid_from, valid_until
    if "max_uses" in sent:
        if body.max_uses is not None and body.max_uses < promo.used_count:
            raise FieldError(
                "max_uses",
                f"This code is already used {promo.used_count} times, so the limit can't "
                f"go below {promo.used_count}.",
            )
        promo.max_uses = body.max_uses
    if body.is_active is not None:
        promo.is_active = body.is_active
    return await _commit_promo(db, event, code)


async def deactivate_promo(db: AsyncSession, event: Event, promo_id: uuid.UUID) -> Event:
    _ensure_editable(event)
    _get_promo(event, promo_id).is_active = False
    return await _reload(db, event)
