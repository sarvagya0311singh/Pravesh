"""Organiser events API: /api/organiser/events/* (organisers and admins only, D-021)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session
from app.core.storage import Storage, get_storage
from app.modules import notify
from app.modules.events import hooks, images, service
from app.modules.events.models import Event, PromoCode, TicketTier
from app.modules.events.schemas import (
    ChangePreview,
    EventCreate,
    EventOut,
    EventSummary,
    EventUpdate,
    FieldChangeOut,
    PromoCreate,
    PromoOut,
    PromoUpdate,
    TierCreate,
    TierOrder,
    TierOut,
    TierUpdate,
)
from app.modules.events.timeutil import to_local
from app.modules.identity import Role, User, require_role

router = APIRouter(prefix="/api/organiser/events", tags=["organiser events"])

Organiser = Annotated[User, Depends(require_role(Role.ORGANISER, Role.ADMIN))]
Db = Annotated[AsyncSession, Depends(get_session)]
Store = Annotated[Storage, Depends(get_storage)]


def _actor(user: User) -> service.Actor:
    return service.Actor(id=user.id, is_admin=user.role == Role.ADMIN)


# --- Response builders -------------------------------------------------------------------


def _local(moment: datetime | None, tz: str) -> datetime | None:
    return to_local(moment, tz) if moment is not None else None


def _tier_out(tier: TicketTier, tz: str) -> TierOut:
    return TierOut(
        id=tier.id,
        name=tier.name,
        description=tier.description,
        price_paise=tier.price_paise,
        quantity=tier.quantity,
        sale_starts_at=tier.sale_starts_at,
        sale_ends_at=tier.sale_ends_at,
        sale_starts_at_local=_local(tier.sale_starts_at, tz),
        sale_ends_at_local=_local(tier.sale_ends_at, tz),
        sort_order=tier.sort_order,
        reserved_count=tier.reserved_count,
        sold_count=tier.sold_count,
    )


def _promo_out(promo: PromoCode, tz: str) -> PromoOut:
    return PromoOut(
        id=promo.id,
        code=promo.code,
        kind=promo.kind,
        value=promo.value,
        max_uses=promo.max_uses,
        valid_from=promo.valid_from,
        valid_until=promo.valid_until,
        valid_from_local=_local(promo.valid_from, tz),
        valid_until_local=_local(promo.valid_until, tz),
        is_active=promo.is_active,
        used_count=promo.used_count,
    )


def _summary_fields(event: Event) -> dict[str, object]:
    return {
        "id": event.id,
        "slug": event.slug,
        "title": event.title,
        "category": event.category,
        "city": event.city,
        "timezone": event.timezone,
        "starts_at": event.starts_at,
        "starts_at_local": to_local(event.starts_at, event.timezone),
        "capacity": event.capacity,
        "status": event.status,
        "tier_count": len(event.tiers),
        "total_quantity": sum(t.quantity for t in event.tiers),
    }


def event_out(event: Event, storage: Storage) -> EventOut:
    tz = event.timezone
    return EventOut.model_validate(
        {
            **_summary_fields(event),
            "organiser_id": event.organiser_id,
            "description": event.description,
            "venue_name": event.venue_name,
            "venue_address": event.venue_address,
            "ends_at": event.ends_at,
            "ends_at_local": to_local(event.ends_at, tz),
            "cover_url": storage.url(event.cover_image_key) if event.cover_image_key else None,
            "published_at": event.published_at,
            "cancelled_at": event.cancelled_at,
            "created_at": event.created_at,
            "updated_at": event.updated_at,
            "tiers": [_tier_out(t, tz) for t in event.tiers],
            "promo_codes": [_promo_out(p, tz) for p in event.promo_codes],
        }
    )


# --- Events ------------------------------------------------------------------------------


@router.get("")
async def list_events(
    user: Organiser,
    db: Db,
    all: Annotated[bool, Query(description="Admins only: every organiser's events")] = False,
) -> list[EventSummary]:
    events = await service.list_events(db, _actor(user), all_events=all)
    return [EventSummary.model_validate(_summary_fields(e)) for e in events]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_event(body: EventCreate, user: Organiser, db: Db, storage: Store) -> EventOut:
    event = await service.create_event(db, _actor(user), body)
    return event_out(event, storage)


@router.get("/{event_id}")
async def get_event(event_id: uuid.UUID, user: Organiser, db: Db, storage: Store) -> EventOut:
    return event_out(await service.get_event(db, event_id, _actor(user)), storage)


@router.patch("/{event_id}")
async def update_event(
    event_id: uuid.UUID, body: EventUpdate, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    out = event_out(await service.update_event(db, event, body), storage)
    # After the commit: send the "event changed" emails the save queued (Milestone 11).
    await notify.send_soon(db)
    return out


@router.post("/{event_id}/change-preview")
async def preview_change(
    event_id: uuid.UUID, body: EventUpdate, user: Organiser, db: Db
) -> ChangePreview:
    """Before saving: would this edit email ticket holders, and how many? Nothing is saved."""
    event = await service.get_event(db, event_id, _actor(user), write=True)
    changes, recipients = await service.preview_update(db, event, body)
    return ChangePreview(
        changes=[FieldChangeOut(**vars(c)) for c in changes], recipients=recipients
    )


@router.delete("/{event_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_event(event_id: uuid.UUID, user: Organiser, db: Db, storage: Store) -> None:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    await service.delete_event(db, storage, event)


@router.post("/{event_id}/publish")
async def publish_event(event_id: uuid.UUID, user: Organiser, db: Db, storage: Store) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.publish_event(db, event), storage)


@router.post("/{event_id}/cancel")
async def cancel_event(event_id: uuid.UUID, user: Organiser, db: Db, storage: Store) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    out = event_out(await service.cancel_event(db, event), storage)
    # After the commit: queue the refunds and emails the cancellation decided (D-062).
    await hooks.run_committed_hooks(db, event_id)
    return out


# --- Cover -------------------------------------------------------------------------------


@router.post("/{event_id}/cover")
async def upload_cover(
    event_id: uuid.UUID, file: UploadFile, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    data = await file.read(images.MAX_UPLOAD_BYTES + 1)
    if len(data) > images.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE,
            "That image is bigger than 5 MB. Choose a smaller file.",
        )
    return event_out(await service.set_cover(db, storage, event, data), storage)


@router.delete("/{event_id}/cover")
async def remove_cover(event_id: uuid.UUID, user: Organiser, db: Db, storage: Store) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.remove_cover(db, storage, event), storage)


# --- Tiers -------------------------------------------------------------------------------


@router.post("/{event_id}/tiers", status_code=status.HTTP_201_CREATED)
async def create_tier(
    event_id: uuid.UUID, body: TierCreate, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.create_tier(db, event, body), storage)


@router.put("/{event_id}/tiers/order")
async def reorder_tiers(
    event_id: uuid.UUID, body: TierOrder, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.reorder_tiers(db, event, body), storage)


@router.patch("/{event_id}/tiers/{tier_id}")
async def update_tier(
    event_id: uuid.UUID,
    tier_id: uuid.UUID,
    body: TierUpdate,
    user: Organiser,
    db: Db,
    storage: Store,
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.update_tier(db, event, tier_id, body), storage)


@router.delete("/{event_id}/tiers/{tier_id}")
async def delete_tier(
    event_id: uuid.UUID, tier_id: uuid.UUID, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.delete_tier(db, event, tier_id), storage)


# --- Promo codes -------------------------------------------------------------------------


@router.post("/{event_id}/promo-codes", status_code=status.HTTP_201_CREATED)
async def create_promo(
    event_id: uuid.UUID, body: PromoCreate, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.create_promo(db, event, body), storage)


@router.patch("/{event_id}/promo-codes/{promo_id}")
async def update_promo(
    event_id: uuid.UUID,
    promo_id: uuid.UUID,
    body: PromoUpdate,
    user: Organiser,
    db: Db,
    storage: Store,
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.update_promo(db, event, promo_id, body), storage)


@router.post("/{event_id}/promo-codes/{promo_id}/deactivate")
async def deactivate_promo(
    event_id: uuid.UUID, promo_id: uuid.UUID, user: Organiser, db: Db, storage: Store
) -> EventOut:
    event = await service.get_event(db, event_id, _actor(user), write=True)
    return event_out(await service.deactivate_promo(db, event, promo_id), storage)
